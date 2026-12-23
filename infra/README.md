# Infraestructura de conocimiento

Esta plantilla prepara una PoC con Azure Blob Storage, Azure AI Search (Foundry IQ) y un recurso y proyecto de Microsoft Foundry. No despliega modelos ni agentes.

## Recursos y comportamiento

- Un contenedor privado `github-knowledge` en una cuenta Storage con HTTPS, TLS 1.2 y claves compartidas deshabilitadas.
- Azure AI Search Basic con identidad administrada, autenticación Entra y semantic ranker gratuito. Es un servicio **de pago**, incluso sin consultas.
- Una conexión de Search en el proyecto Foundry.
- La fuente Blob `ks-github`, con extracción mínima, sin embeddings ni descripción de imágenes, y comprobación de cambios cada hora.
- La base `kb-brain`, con recuperación `minimal` y salida `extractiveData`. Sin modelos no hay búsqueda vectorial, planificación con LLM ni síntesis de respuestas.

La fuente y la base son objetos del **plano de datos de Search**, no recursos ARM: el script las crea mediante REST después del Bicep. La creación no implica que los documentos se hayan indexado correctamente. Comprueba el estado y los errores de indexación en Azure AI Search.

El contenedor empieza vacío. El script **no sincroniza GitHub con Blob Storage**; esa publicación la realizan los workflows de los cinco repositorios de servicio descritos más abajo. Search solo indexa contenido compatible; verifica el resultado para cada formato y no supongas que analiza el código fuente como un compilador.

## Requisitos

1. Azure CLI, Git, GitHub CLI y Python 3; Bicep debe estar disponible en Azure CLI (`az bicep version`) y GitHub CLI debe poder consultar el propietario (`gh auth login`).
2. Iniciar sesión con un **usuario** Entra mediante `az login` y seleccionar la suscripción con `az account set --subscription <suscripcion>`. El script no admite sesiones de service principal ni identidad administrada.
3. Permisos para crear aplicaciones y service principals en Entra y administrar sus credenciales federadas; además, permisos para crear el grupo, los recursos y las asignaciones RBAC, incluido `Microsoft.Authorization/roleAssignments/write` en los ámbitos correspondientes. Las políticas del tenant pueden requerir que un administrador habilite el registro de aplicaciones.
4. Acceso de red saliente a Azure Resource Manager, Microsoft Entra y al endpoint público de Search.

La plantilla asigna al usuario los roles Search Service Contributor y Search Index Data Contributor en Search, Storage Blob Data Contributor en el contenedor y Foundry User en el proyecto. Search obtiene Storage Blob Data Reader en la cuenta y la identidad del proyecto obtiene Search Index Data Reader en Search. Las asignaciones pueden tardar en propagarse.

## Despliegue

Desde este directorio:

```bash
python3 deploy.py <nombre-resource-group>
```

Si el grupo no existe, se crea en `swedencentral`. Si ya existe, se usa su región: debe admitir Search con agentic retrieval y Foundry; la disponibilidad y la cuota se comprueban al desplegar. Los nombres de los recursos incorporan un sufijo estable derivado de la suscripción y el grupo.

El script crea la fuente y la base solo si no existen; si ya existen, comprueba los ajustes visibles y no las sobrescribe. También crea o reutiliza la aplicación Entra `brain-github-publisher-<storage-account>`, su service principal y una credencial federada flexible para `main` de los repositorios del propietario GitHub. Asigna **Storage Blob Data Contributor** al contenedor `github-knowledge` y muestra los cuatro valores que hay que configurar como variables de Actions. No crea client secret: el workflow se autentica mediante OIDC. Search puede ocultar la cadena de conexión al consultarla: en ese caso el script avisa y **no puede comprobar que la fuente existente apunte a la cuenta correcta**. Revísala manualmente antes de reutilizarla. Bicep administra los recursos con los nombres generados y puede actualizar su configuración al repetirse: utiliza un grupo dedicado a la PoC y revisa la plantilla antes de ejecutarla.

## Publicación desde GitHub Actions

Los cinco repositorios de servicio tienen un workflow que se ejecuta con cualquier cambio bajo `docs/codebase/` en `main`, o manualmente desde GitHub Actions en `main`. En cada ejecución publica solo `ARCHITECTURE.md`, `CONVENTIONS.md`, `INTEGRATIONS.md`, `STACK.md` y `STRUCTURE.md`; los cambios en `CONCERNS.md`, `TESTING.md` u otros archivos de ese directorio también activan el workflow, pero esos archivos no se publican.

Los blobs se nombran `<repositorio-GitHub>/<archivo>.md`, por ejemplo `kb-account-service/ARCHITECTURE.md`. Azure Blob usa nombres con prefijos para representar directorios virtuales. La fuente `ks-github` lee el contenedor completo `github-knowledge` (sin `folderPath`), por lo que Foundry IQ puede ingerir los documentos de todos los repositorios desde esa estructura. El indexador se ejecuta cada hora; la publicación en Blob no implica que el documento aparezca inmediatamente en la base.

Después del despliegue:

1. El script detecta el propietario GitHub desde el remoto `origin` de `knowledge-base-poc` y consulta su ID numérico. Para otro propietario, configura `BRAIN_GITHUB_OWNER` antes de ejecutarlo. Crea mediante Microsoft Graph beta una [credencial federada flexible en preview](https://learn.microsoft.com/entra/workload-id/workload-identities-flexible-federated-identity-credentials), con emisor `https://token.actions.githubusercontent.com`, audiencia `api://AzureADTokenExchange` y esta expresión:

   ```text
   claims['sub'] matches 'repo:<OWNER>*:ref:refs/heads/main' and claims['repository_owner_id'] eq '<OWNER_ID>'
   ```

   Acepta los formatos habituales de subject de GitHub basados en nombres o IDs inmutables. Autoriza potencialmente **cualquier workflow de `main` de cualquier repositorio del propietario** que pueda solicitar un token OIDC; todos comparten los permisos de la aplicación sobre el contenedor. No proporciona aislamiento por repositorio. Revisa las credenciales ya existentes: el script no elimina ni modifica otras credenciales federadas, que pueden seguir autorizando el acceso.
2. Configura las variables de Actions en cada repositorio consumidor. Con Azure CLI y GitHub CLI autenticados y permisos de administración sobre el repositorio, desde `infra/`:

   ```bash
   python3 configure-repo.py OWNER/REPOSITORIO --resource-group <grupo> --app-id <application-client-id>
   ```

   El script usa la suscripción activa, busca una única cuenta Storage en el grupo indicado y comprueba que la aplicación tenga un service principal en el tenant activo. Si omites `--app-id`, busca la aplicación `brain-github-publisher-<storage-account>`. Si hay varias cuentas, indica `--storage-account <cuenta>`. No sobrescribe variables diferentes salvo que indiques `--overwrite`; si falla durante la escritura, puede haber configurado algunas variables y puedes repetirlo.

   Configura y verifica `BRAIN_AZURE_CLIENT_ID`, `BRAIN_AZURE_TENANT_ID`, `BRAIN_AZURE_SUBSCRIPTION_ID` y `BRAIN_STORAGE_ACCOUNT_NAME`. Son variables, no secretos. También puedes configurarlas manualmente o como variables de organización limitadas a esos repositorios. El script **no crea ni valida** la credencial OIDC para el repositorio ni los permisos de Storage: asegúrate de que la aplicación tenga una credencial federada para `main` y el rol indicado. No genera secretos.
3. Publica los cinco workflows y ejecuta uno manualmente en `main` o fusiona un cambio bajo `docs/codebase/`. Comprueba el run de Actions, los blobs bajo el nombre real de cada repositorio y el estado/errores del indexador `ks-github` en Azure AI Search.

El workflow actualiza los cinco nombres permitidos y elimina del prefijo de ese repositorio un blob correspondiente si el archivo permitido ya no existe en el repo. No borra otros nombres ni los blobs de otros repositorios.

## Seguridad y costes

Los endpoints son públicos, aunque requieren autenticación; esto **no es aislamiento de red privado**. La solución no configura seguridad documental por usuario o repositorio: cualquiera con acceso de lectura al índice puede consultar el contenido indexado. No cargues información sensible sin diseñar controles de acceso, red y gobierno adicionales.

Search Basic, almacenamiento y operaciones pueden generar costes. Revisa precios y cuota antes de ejecutar el script. Las características y contratos de Foundry IQ dependen de la región y de la versión de API.

## Resolución de problemas

- **403 después del despliegue:** el script reintenta errores 403 del plano de datos durante un máximo de dos minutos. Comprueba los roles y espera su propagación antes de repetirlo.
- **Fallo en el Bicep o en RBAC:** comprueba cuota, políticas, disponibilidad regional y permisos para asignar roles. El despliegue puede haber creado recursos parcialmente; corrige la causa y vuelve a ejecutarlo.
- **`RoleAssignmentUpdateNotPermitted` tras recrear Search:** la nueva identidad administrada tiene otro ID y Storage puede conservar la asignación de la identidad anterior. Compara los IDs y confirma que la identidad anterior ya no existe; elimina únicamente su asignación huérfana de **Storage Blob Data Reader** en esa cuenta y vuelve a ejecutar el despliegue. No elimines asignaciones de otras identidades.
- **Fuente o base con configuración diferente:** el script no sobrescribe el objeto existente. Revísalo y decide cómo reconciliarlo antes de volver a ejecutar.
- **Documentos no aparecen:** revisa la conexión de origen, los permisos de la identidad de Search, el formato de los blobs y el historial de ejecuciones del indexador. La indexación es asíncrona.

Referencias: [fuente Blob](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-blob), [knowledge base](https://learn.microsoft.com/azure/search/agentic-retrieval-how-to-create-knowledge-base), [RBAC de Search](https://learn.microsoft.com/azure/search/search-security-rbac) y [regiones](https://learn.microsoft.com/azure/search/search-region-support).
