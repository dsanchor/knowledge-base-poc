# Infraestructura de conocimiento

Esta plantilla prepara una PoC con Azure Blob Storage, Azure AI Search (Foundry IQ), un recurso y proyecto de Microsoft Foundry, un despliegue de modelo, Application Insights y un toolbox de GitHub MCP. No crea agentes.

## Recursos y comportamiento

- Un contenedor privado `github-knowledge` en una cuenta Storage con HTTPS, TLS 1.2 y claves compartidas deshabilitadas.
- Azure AI Search Basic con identidad administrada, autenticación Entra y semantic ranker gratuito. Es un servicio **de pago**, incluso sin consultas.
- Una conexión de Search en el proyecto Foundry.
- Application Insights con un workspace de Log Analytics y una conexión `appinsights-brain` al proyecto Foundry para las trazas de los agentes.
- El modelo `gpt-5.6-sol`, versión `2026-07-09`, con SKU `GlobalStandard` y capacidad de 425.000 tokens por minuto (425 unidades de capacidad), como en el despliegue existente. Requiere cuota y disponibilidad en la región del recurso Foundry; el procesamiento de Global puede realizarse fuera de dicha región.
- La fuente Blob `ks-github`, con extracción mínima, sin embeddings ni descripción de imágenes, y comprobación de cambios cada hora.
- La base `kb-brain`, con recuperación `minimal` y salida `extractiveData`. Sin modelos no hay búsqueda vectorial, planificación con LLM ni síntesis de respuestas.
- Una cuenta Storage independiente `stgraph...`, con contenedor privado `graph-knowledge`, soft delete de siete días y versionado desactivado; incluye caché de enriquecimiento con reprocesamiento.
- La fuente `ks-graph` y una base nueva `kb-brain-graph` con `ks-github` y `ks-graph`, en la API preview de Entity Graph. La ingesta usa despliegues existentes `gpt-5` y `text-embedding-3-large`; las consultas de grafo usan `gpt-5.6-sol` y la base tiene razonamiento `medium`.
- La conexión `brain-github-mcp`, con OAuth gestionado de GitHub; el toolbox `brain-github`, con una allowlist de operaciones de lectura; y una conexión versionada para que un agente acceda al toolbox con identidad del usuario.

La fuente y la base son objetos del **plano de datos de Search**, no recursos ARM: el script las crea mediante REST después del Bicep. La creación no implica que los documentos se hayan indexado correctamente. Comprueba el estado y los errores de indexación en Azure AI Search.

El contenedor empieza vacío. El script **no sincroniza GitHub con Blob Storage**; esa publicación la realizan los workflows de los cinco repositorios de servicio descritos más abajo. Search solo indexa contenido compatible; verifica el resultado para cada formato y no supongas que analiza el código fuente como un compilador.

## Requisitos

1. Azure CLI, Azure Developer CLI (`azd`), Git, GitHub CLI y Python 3; Bicep debe estar disponible en Azure CLI (`az bicep version`) y GitHub CLI debe poder consultar el propietario (`gh auth login`). Para el toolbox se necesitan las extensiones de azd `azure.ai.connections` y `azure.ai.toolboxes` y autenticación de azd con acceso al proyecto Foundry.
2. Iniciar sesión con un **usuario** Entra mediante `az login` y seleccionar la suscripción con `az account set --subscription <suscripcion>`. El script no admite sesiones de service principal ni identidad administrada.
3. Permisos para crear aplicaciones y service principals en Entra y administrar sus credenciales federadas; además, permisos para crear el grupo, los recursos, el despliegue de modelo, las conexiones y el toolbox de Foundry y las asignaciones RBAC, incluido `Microsoft.Authorization/roleAssignments/write` en los ámbitos correspondientes. Las políticas del tenant pueden requerir que un administrador habilite el registro de aplicaciones. Consulta los permisos de conexión y toolbox en la [guía de autenticación de toolboxes](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/tool-authentication).
4. Acceso de red saliente a Azure Resource Manager, Microsoft Entra y al endpoint público de Search.

La plantilla asigna al usuario los roles Search Service Contributor y Search Index Data Contributor en Search, Storage Blob Data Contributor en cada contenedor y Foundry User en el proyecto. Search obtiene Storage Blob Data Reader en la cuenta documental y la identidad del proyecto obtiene Search Index Data Reader en Search. Para gestionar la caché, Search recibe Storage Blob Data Contributor y Storage Table Data Contributor en toda la cuenta de grafo; por tanto también puede modificar sus documentos de entrada. Search recibe Cognitive Services OpenAI User sobre Foundry para usar los modelos. Las asignaciones pueden tardar en propagarse.

## Despliegue

Desde este directorio:

```bash
python3 deploy.py <nombre-resource-group>
```

Si el grupo no existe, se crea en `swedencentral`. Si ya existe, se usa su región: debe admitir Search con agentic retrieval y Foundry; la disponibilidad y la cuota se comprueban al desplegar. Los nombres de los recursos incorporan un sufijo estable derivado de la suscripción y el grupo.

Un despliegue nuevo del modelo necesita 425 unidades de cuota disponibles para `gpt-5.6-sol` y `GlobalStandard` en esa región. Si no hay suficiente cuota, solicita un aumento o libera capacidad de forma controlada antes de repetir el despliegue; no se modifican otros despliegues automáticamente. La compatibilidad del modelo con el agente y el Copilot harness debe comprobarse por separado en Foundry.

El grafo requiere además que existan y estén listos los despliegues `gpt-5` y `text-embedding-3-large`; la plantilla no los crea. En un entorno nuevo hay que provisionarlos expresamente tras revisar región, cuota, permisos y coste. El script comprueba sus nombres y estado, pero no demuestra que la extracción funcione.

El script crea las fuentes y bases solo si no existen; si ya existen, comprueba los ajustes visibles y no las sobrescribe. También crea o reutiliza la aplicación Entra `brain-github-publisher-<storage-account>`, su service principal y una credencial federada flexible para `main` de los repositorios del propietario GitHub. Asigna **Storage Blob Data Contributor** a ambos contenedores y muestra las cinco variables de Actions. No crea client secret: el workflow se autentica mediante OIDC. Search puede ocultar las conexiones de origen y caché: el script avisa y **no puede comprobar las cuentas ocultas**. Revísalas manualmente antes de reutilizarlas. Bicep puede actualizar recursos existentes: revisa siempre `what-if` antes de ejecutarlo.

En la PoC existente se desplegó únicamente [`graph.bicep`](graph.bicep): la previsualización del despliegue completo indicaba posibles cambios en conexiones existentes de Foundry. No ejecutes `deploy.py` sobre un entorno existente sin revisar y resolver antes esos cambios.

El script también crea o comprueba las conexiones y el toolbox de GitHub descritos a continuación. Si detecta una configuración anterior que requería aprobación, con o sin Tool Search o la herramienta inexistente `get_repository_tree`, crea o reutiliza una versión corregida, configura una conexión específica y la publica como predeterminada. Ante otras diferencias se detiene sin sobrescribirlas. El despliegue puede quedar parcialmente completado si falla un paso posterior; corrige la causa y vuelve a ejecutarlo.

## Trazas del agente

La conexión `appinsights-brain` utiliza autenticación por clave de ingesta y requiere que la autenticación local esté habilitada en Application Insights. La plantilla obtiene la cadena de conexión del recurso durante el despliegue; no se incluye como valor literal en el repositorio. Antes de aplicar la plantilla a un proyecto existente, comprueba que no tenga ya otra conexión de categoría `AppInsights`: Foundry solo admite una.

En Foundry, abre **Build → Agents → Traces**, ejecuta el agente y comprueba que aparece una traza nueva. Crear la conexión por sí solo no confirma que la ingesta funcione; los permisos de consulta y la propagación pueden afectar a la comprobación. Para consultar las trazas se requiere acceso a Application Insights y el rol **Log Analytics Reader**; si las tablas están protegidas pueden necesitarse permisos adicionales. Consulta [configuración de trazas en Foundry](https://learn.microsoft.com/azure/foundry/observability/how-to/trace-agent-setup).

Las trazas pueden incluir prompts, respuestas, argumentos y resultados de herramientas. Revisa las políticas de acceso, privacidad, retención y costes antes de utilizar información sensible.

## Toolbox GitHub MCP

El despliegue configura:

1. `brain-github-mcp`: conexión `RemoteTool` al GitHub MCP gestionado con `OAuth2`, conector `foundrygithubmcp` del catálogo de Foundry y sin client ID ni client secret propios.
2. `brain-github`: toolbox con la configuración de [`github-toolbox.json`](github-toolbox.json). Declara `X-MCP-Readonly: true`, una allowlist de operaciones de exploración y `require_approval: never`. El endpoint devuelto está fijado a una versión del toolbox.
3. `brain-github-tb-v<versión>`: conexión `RemoteTool` al endpoint de esa versión, con `UserEntraToken` y audiencia `https://ai.azure.com`. Es la conexión que debe utilizar un agente con Copilot harness para propagar la identidad de su usuario hasta el toolbox. Las conexiones a versiones anteriores se conservan.

El primer uso requiere que cada persona complete el consentimiento OAuth en Foundry y autorice su propia cuenta de GitHub; el agente no utiliza la identidad OIDC que publica blobs. La llamada puede devolver `CONSENT_REQUIRED` (`-32006`) hasta completar la autorización. Después, volver a intentar y verificar con esa identidad las herramientas disponibles y una lectura autorizada. El consumidor necesita los permisos de Foundry correspondientes y estar en el mismo tenant del proyecto; consulta la [autenticación de toolboxes](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/tool-authentication).

Tool Search está desactivado: la versión 4 con Tool Search devolvía `HTTP_400 invalid_payload` durante `tools/list`; la versión 5 sin él permitió inicializar el agente. Esta observación no identifica la causa interna del error. Tras el consentimiento, comprobar con `tools/list` que se exponen únicamente las operaciones permitidas y probar una lectura autorizada. Las llamadas no requieren aprobación interactiva; revisa los permisos antes de usarlo.

Para explorar directorios y leer archivos se utiliza `get_file_contents`; `get_repository_tree` no está disponible en este servidor y no debe añadirse a `allowed_tools`.

**Permisos:** el catálogo anuncia los scopes GitHub `repo` y `read:user`. `repo` puede conceder acceso de escritura amplio a la aplicación OAuth, aunque el toolbox solicite solo lectura. Revisar la pantalla de consentimiento y las políticas de la organización antes de autorizar. La cabecera y la allowlist restringen el toolbox, no reducen los scopes del token ni sustituyen los permisos de GitHub. Comprobar tras el consentimiento que el servidor aplica la cabecera; hasta entonces no se ha verificado el comportamiento efectivo de solo lectura.

El agente debe conectarse al endpoint versionado y la conexión mostrados por `deploy.py`. La versión, la URL y los metadatos de esa conexión deben coincidir. Al actualizar, los agentes fijados a la versión anterior deben cambiar explícitamente al nuevo endpoint y a su conexión. La conexión a `kb-brain` es independiente y la PoC no configura filtrado documental por usuario en el índice.

## Entity Graph y ontología

Entity Graph es **Public Preview** y se configura mediante la API `2026-11-01-preview`. La cuenta `stgraph...` está aislada de la cuenta documental y se usa tanto para el contenedor `graph-knowledge` como para la caché administrada de Search. El borrado temporal nativo se activa antes de crear la fuente; el versionado está deshabilitado. La caché se configura con `enableReprocessing: true` al crear la fuente para permitir la evolución posterior de la ontología; su cuenta y su identidad no se pueden cambiar ni retirar de la fuente. No modificar directamente sus blobs o tablas.

La ontología inicial está en [`graph-ontology.json`](graph-ontology.json). Para crearla:

1. Acordar preguntas, vocabulario y evidencias con quienes conocen las fuentes. La v1 define `Sistema`, `Componente`, `Interfaz`, `AlmacenDatos` y `Evento`, y las relaciones dirigidas `perteneceA`, `llamaA`, `expone`, `invoca`, `usaAlmacen`, `publica` y `consume`. Sus dominios y rangos deben coincidir con el contrato del [skill](../skills/map-repository-relationships/SKILL.md).
2. Expresar clases como `owl:Class` y relaciones como `owl:ObjectProperty`, con `rdfs:domain`, `rdfs:range` y descripciones, en el subconjunto JSON-LD admitido por Search. El script serializa el JSON como cadena en `graphExtraction.ontology.value`, con `kind: inline` y nombre `system-relationships-v1`, al crear `ks-graph`.
3. Versionar cualquier revisión de la ontología y actualizar de forma coordinada el contrato, productores y documentos. Probar primero con un corpus y preguntas representativas. El script detecta diferencias y **no actualiza** una fuente existente: revisar la documentación preview, el impacto y los costes de reprocesamiento, y aplicar una actualización explícita y controlada con la API antes de reconciliar el código. La caché habilita el escenario, pero no verifica la actualización ni garantiza fusión de identidades. Sin caché configurada inicialmente no se admiten cambios posteriores de ontología.

En `brain-poc-rg` se crearon `ks-graph` y `kb-brain-graph` sin modificar `kb-brain`. Search generó `ks-graph-index`, `ks-graph-graph-index`, indexador y skillset; el origen generado tiene detección de borrado temporal nativo y el indexador tiene caché con reprocesamiento. El 24 de diciembre de 2026 se procesaron cinco documentos sin errores y se escribieron 47 triples en esa sincronización. Una consulta directa y una petición a `kb-brain-graph` con `minimal` devolvieron tres relaciones, con actividad `graphSearch` exitosa. Esto no valida la exactitud de las relaciones, la procedencia de cada arista ni el uso del grafo en las pruebas anteriores del agente.

La base usa ahora `medium`, con instrucciones de consultar el grafo para relaciones, usar documentos para identificar nombres alternativos y, cuando sea posible, volver a consultar el grafo. Las instrucciones también exigen distinguir resultados del grafo e inferencias. `medium` puede hacer una segunda iteración si considera insuficientes los resultados, pero no garantiza una nueva consulta del grafo ni resuelve identidades automáticamente; comprobar las actividades y GQL con documentos representativos. Puede aumentar la latencia y el coste y requiere disponibilidad regional.

La prueba anterior con `minimal` usó `intents` semánticos en lugar de `messages`; aunque no hubo planificación general con LLM en ese modo, el modelo sí generó GQL para `graphSearch`. Una base existente con ajustes diferentes no se actualiza automáticamente: el script se detiene y requiere una reconciliación explícita.

Tras publicar documentos revisados, consultar `GET /knowledgesources('ks-graph')/status?api-version=2026-11-01-preview`, esperar `lastSynchronizationState.endTime` y comprobar errores e `itemsUpdatesFailed`. Luego contrastar relaciones con sus evidencias mediante GQL y consultas a la base; solicitar `graphParameters.provenance.kind: hydrate` para comprobar los fragmentos de respaldo. La procedencia por defecto es `none`; no se ha verificado que el MCP del agente permita activar hidratación. Una sincronización correcta o un índice creado no demuestran extracción correcta.

La misma fuente admite documentos de productores futuros en otros prefijos, como `mainframe/<sistema>/<origen>/...`, si respetan el contrato y tienen identidad, revisión y permisos propios. Los prefijos no aíslan permisos. No hay propagación automática de permisos de GitHub, ni fusión garantizada de entidades entre fuentes; no cargar contenidos con ámbitos distintos sin aislamiento validado. La baja de un repositorio u otra fuente requiere reconciliación externa y pruebas de retirada de relaciones y evidencias compartidas.

Referencias: [Entity Graph](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-entity-graph), [caché de enriquecimiento](https://learn.microsoft.com/azure/search/enrichment-cache-how-to-configure) y [acceso administrado a Storage](https://learn.microsoft.com/azure/search/search-howto-managed-identities-storage).

## Publicación desde GitHub Actions

Los cinco workflows se ejecutan con cambios bajo `docs/codebase/` o `docs/graph/` en `main`, o manualmente desde GitHub Actions en `main`. En cada ejecución publican solo `ARCHITECTURE.md`, `CONVENTIONS.md`, `INTEGRATIONS.md`, `STACK.md` y `STRUCTURE.md`, además de `docs/graph/RELATIONSHIPS.md` en la cuenta separada. Los cambios en otros archivos también activan el workflow, pero esos archivos no se publican.

Los blobs se nombran `<propietario>/<repositorio-GitHub>/<archivo>.md`, por ejemplo `OWNER/kb-account-service/ARCHITECTURE.md`. Cada copia publicada incluye en su cabecera la identidad y URL del repositorio, la rama de publicación y la ruta original del documento; los archivos del repositorio no se modifican. La rama de publicación no identifica necesariamente el commit de código analizado, que permanece en el contenido original. Azure Blob usa nombres con prefijos para representar directorios virtuales. La fuente `ks-github` lee el contenedor completo `github-knowledge` (sin `folderPath`), por lo que Foundry IQ puede ingerir los documentos de todos los repositorios desde esa estructura. El indexador se ejecuta cada hora; la publicación en Blob no implica que el documento aparezca inmediatamente en la base.

Después del despliegue:

1. El script detecta el propietario GitHub desde el remoto `origin` de `knowledge-base-poc` y consulta su ID numérico. Para otro propietario, configura `BRAIN_GITHUB_OWNER` antes de ejecutarlo. Crea mediante Microsoft Graph beta una [credencial federada flexible en preview](https://learn.microsoft.com/entra/workload-id/workload-identities-flexible-federated-identity-credentials), con emisor `https://token.actions.githubusercontent.com`, audiencia `api://AzureADTokenExchange` y esta expresión:

   ```text
   claims['sub'] matches 'repo:<OWNER>*:ref:refs/heads/main' and claims['repository_owner_id'] eq '<OWNER_ID>'
   ```

   Acepta los formatos habituales de subject de GitHub basados en nombres o IDs inmutables. Autoriza potencialmente **cualquier workflow de `main` de cualquier repositorio del propietario** que pueda solicitar un token OIDC; todos comparten los permisos de la aplicación sobre el contenedor. No proporciona aislamiento por repositorio. Revisa las credenciales ya existentes: el script no elimina ni modifica otras credenciales federadas, que pueden seguir autorizando el acceso.
2. Configura las variables de Actions en cada repositorio consumidor. Con Azure CLI y GitHub CLI autenticados y permisos de administración sobre el repositorio, desde `infra/`:

   ```bash
   python3 configure-repo.py OWNER/REPOSITORIO --resource-group <grupo> --storage-account <cuenta-documental> --graph-storage-account <cuenta-grafo> --app-id <application-client-id>
   ```

   El script usa la suscripción activa y comprueba ambas cuentas y el service principal en el tenant activo. Si omites `--app-id`, busca la aplicación `brain-github-publisher-<storage-account>`. Si omites `--graph-storage-account`, deduce `stgraph...` de `stbrain...`. No sobrescribe variables diferentes salvo que indiques `--overwrite`; si falla durante la escritura, puede haber configurado algunas variables y puedes repetirlo.

   Configura y verifica `BRAIN_AZURE_CLIENT_ID`, `BRAIN_AZURE_TENANT_ID`, `BRAIN_AZURE_SUBSCRIPTION_ID`, `BRAIN_STORAGE_ACCOUNT_NAME` y `BRAIN_GRAPH_STORAGE_ACCOUNT_NAME`. Son variables, no secretos. También puedes configurarlas manualmente o como variables de organización limitadas a esos repositorios. El script **no crea ni valida** la credencial OIDC ni los permisos de Storage: asegúrate de que la aplicación tenga una credencial federada para `main` y el rol en ambos contenedores. No genera secretos.
3. Publica los cinco workflows y ejecuta uno manualmente en `main` o fusiona un cambio bajo `docs/codebase/`. Comprueba el run de Actions, los blobs bajo el nombre real de cada repositorio y el estado/errores del indexador `ks-github` en Azure AI Search.

El workflow actualiza los cinco nombres permitidos y elimina del prefijo de ese repositorio un blob correspondiente si el archivo permitido ya no existe en el repo. No borra otros nombres ni los blobs de otros repositorios.

En la cuenta de grafo publica `github/<OWNER>/<REPO>/RELATIONSHIPS.md` con cabecera de procedencia, o elimina solo ese blob si falta el archivo. El publicador compartido tiene acceso a todo el contenedor: no hay aislamiento entre repositorios. Aunque el origen generado tenga detección de soft delete, debe probarse la eliminación de las relaciones y la reconciliación de fuentes eliminadas o renombradas.

Los blobs del formato anterior `<repositorio-GitHub>/<archivo>.md` no se eliminan automáticamente. Tras comprobar la nueva publicación, limpia manualmente solo los prefijos antiguos correspondientes. La infraestructura no configura detección de borrados en el índice: verifica o reconcilia el índice para evitar resultados antiguos.

## Seguridad y costes

Los endpoints son públicos, aunque requieren autenticación; esto **no es aislamiento de red privado**. La solución no configura seguridad documental por usuario o repositorio: cualquiera con acceso de lectura al índice puede consultar el contenido indexado. No cargues información sensible sin diseñar controles de acceso, red y gobierno adicionales.

Search Basic, almacenamiento, operaciones, inferencia del modelo e ingesta y retención de telemetría pueden generar costes. Revisa precios y cuota antes de ejecutar el script. Las características y contratos de Foundry IQ dependen de la región y de la versión de API.

## Resolución de problemas

- **403 después del despliegue:** el script reintenta errores 403 del plano de datos durante un máximo de dos minutos. Comprueba los roles y espera su propagación antes de repetirlo.
- **Fallo en el Bicep o en RBAC:** comprueba cuota, políticas, disponibilidad regional y permisos para asignar roles. El despliegue puede haber creado recursos parcialmente; corrige la causa y vuelve a ejecutarlo.
- **`RoleAssignmentUpdateNotPermitted` tras recrear Search:** la nueva identidad administrada tiene otro ID y Storage puede conservar la asignación de la identidad anterior. Compara los IDs y confirma que la identidad anterior ya no existe; elimina únicamente su asignación huérfana de **Storage Blob Data Reader** en esa cuenta y vuelve a ejecutar el despliegue. No elimines asignaciones de otras identidades.
- **Fuente o base con configuración diferente:** el script no sobrescribe el objeto existente. Revísalo y decide cómo reconciliarlo antes de volver a ejecutar.
- **Conexión o toolbox de GitHub con configuración diferente:** el script no los sobrescribe. Revisa la versión, el endpoint, la autenticación y las operaciones antes de decidir cómo reconciliarlos.
- **`CONSENT_REQUIRED` al consultar el toolbox:** cada usuario debe completar su autorización OAuth en Foundry y repetir la llamada. Un toolbox creado o una conexión existente no demuestran que GitHub haya autorizado al usuario.
- **`INVALID_ALLOWED_TOOLS` con `get_repository_tree`:** actualiza el toolbox con el script y cambia manualmente el agente al endpoint y la conexión versionados que muestra el despliegue. Las conexiones fijadas a una versión anterior no cambian automáticamente.
- **Documentos no aparecen:** revisa la conexión de origen, los permisos de la identidad de Search, el formato de los blobs y el historial de ejecuciones del indexador. La indexación es asíncrona.

Referencias: [fuente Blob](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-blob), [knowledge base](https://learn.microsoft.com/azure/search/agentic-retrieval-how-to-create-knowledge-base), [RBAC de Search](https://learn.microsoft.com/azure/search/search-security-rbac) y [regiones](https://learn.microsoft.com/azure/search/search-region-support).
