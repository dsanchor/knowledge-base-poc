# Knowledge Base PoC

Este repositorio reúne los recursos compartidos para generar y consultar conocimiento técnico de varios repositorios de código. La PoC utiliza cinco servicios Java de ejemplo, GitHub Agentic Workflows, Azure Blob Storage y Foundry IQ sobre Azure AI Search.

## El problema

La información sobre la arquitectura, las convenciones y las integraciones suele estar repartida entre repositorios y puede quedar desactualizada. Esto dificulta localizar funcionalidades y entender las relaciones entre servicios, especialmente cuando una consulta requiere información de más de un repositorio.

## El planteamiento

Cada repositorio conserva su código y su documentación. Dos skills compartidos ayudan a generar documentación de codebase y relaciones técnicas con referencias a sus fuentes. Un workflow propone los cambios mediante una pull request en el propio repositorio; tras su revisión y fusión, otro workflow publica una selección de documentos de codebase en Blob Storage. Foundry IQ ingiere ese contenido en Azure AI Search para ponerlo a disposición de consultas `retrieve`.

```text
Skills compartidos + código de cada servicio
  → Agentic Workflow → PR de documentación → revisión y merge
  → workflow de publicación → Blob Storage
  → fuente e indexador de Foundry IQ → índice de Azure AI Search
  → knowledge base → consulta retrieve
```

La documentación generada es una interpretación del código, no una especificación funcional aprobada. Debe revisarse junto con las evidencias antes de fusionarla. La PoC ingiere los documentos seleccionados, no todos los archivos de código fuente.

## Contenido del repositorio

| Ruta | Contenido |
|---|---|
| [`skills/acquire-codebase-knowledge/`](skills/acquire-codebase-knowledge/) | Skill compartido, script de análisis, referencias y plantillas de documentación. |
| [`skills/acquire-codebase-knowledge/LICENSE`](skills/acquire-codebase-knowledge/LICENSE) | Licencia MIT del skill de origen. |
| [`skills/map-repository-relationships/SKILL.md`](skills/map-repository-relationships/SKILL.md) | Skill propio para documentar entidades y relaciones técnicas con evidencia, como entrada futura para un grafo. |
| [`infra/`](infra/) | Plantilla Bicep, scripts de despliegue y configuración, y pruebas de infraestructura. |
| [`infra/README.md`](infra/README.md) | Requisitos, despliegue de Azure, identidad, permisos, costes y resolución de problemas. |
| [`agent/instructions.md`](agent/instructions.md) | Instrucciones del agente Cerebro para consultar la knowledge base y explorar GitHub en modo lectura. |

El skill procede de [github/awesome-copilot](https://github.com/github/awesome-copilot/tree/72b50b3a8e3730d0d4f715cb8202740894414f74/skills/acquire-codebase-knowledge), commit `72b50b3a8e3730d0d4f715cb8202740894414f74`, versión `1.3` según su `SKILL.md`. Los archivos del skill se han copiado sin modificar; la licencia se ha añadido junto a ellos.

Los workflows de generación y publicación se encuentran en cada repositorio consumidor, no en este repositorio central. Compartir los skills tampoco los instala automáticamente en esos repositorios ni en los runners.

## Documentos y publicación

El skill trabaja con siete documentos en `docs/codebase/`:

| Documento | Contenido | Se publica en Blob |
|---|---|---|
| `STACK.md` | Tecnologías y dependencias | Sí |
| `STRUCTURE.md` | Organización del repositorio | Sí |
| `ARCHITECTURE.md` | Arquitectura y componentes | Sí |
| `CONVENTIONS.md` | Convenciones observadas | Sí |
| `INTEGRATIONS.md` | Integraciones y dependencias externas | Sí |
| `TESTING.md` | Pruebas | No |
| `CONCERNS.md` | Riesgos y aspectos a revisar | No |

El workflow de publicación copia únicamente los cinco documentos permitidos al contenedor compartido, con la ruta `<propietario>/<repositorio>/<archivo>.md`. Añade a la copia publicada la identidad y URL del repositorio, la rama de publicación y la ruta del documento, sin modificar los archivos originales. Cada repositorio mantiene su propia documentación y su propio prefijo.

El segundo skill propone `docs/graph/RELATIONSHIPS.md` con relaciones dirigidas respaldadas, entidades, evidencias y SHA de código analizado. Su contrato 3.0 usa secciones y prosa clara, sin exigir numeración ni predicados literales de la ontología; mantiene las cuestiones pendientes fuera del documento ingerido y las comunica en el resumen de la PR. No se inventan identidades ni relaciones entre componentes. Los workflows deben fijar el SHA del skill; los documentos existentes deben regenerarse y revisarse, y la extracción desde el nuevo formato debe validarse.

El workflow de publicación copia ese archivo a la cuenta independiente de grafo, en `graph-knowledge/github/<propietario>/<repositorio>/RELATIONSHIPS.md`. La fuente `ks-graph` y la base de prueba `kb-brain-graph` están creadas en Azure; en la primera sincronización el contenedor estaba vacío. Los adaptadores de otras fuentes son propuestas. Generar el Markdown no demuestra que la extracción haya funcionado.

## Agente Cerebro

El agente utiliza [`agent/instructions.md`](agent/instructions.md) para responder preguntas sobre servicios y repositorios. Para las preguntas técnicas, consulta primero `kb-brain`; cuando necesita comprobar código, versiones, integraciones o historia, explora de forma acotada los repositorios autorizados mediante GitHub MCP. Sus respuestas distinguen la documentación indexada del código comprobado e incluyen las referencias disponibles.

Las instrucciones de exploración están inspiradas en [codebase-exploration](https://github.com/github/github-mcp-server/blob/main/pkg/skills/catalog/skills/codebase-exploration/SKILL.md). Son instrucciones propias del agente: no instalan automáticamente ese skill ni conceden acceso a las herramientas.

### Crear el agente en el portal de Foundry

La infraestructura prepara los recursos de conocimiento y el toolbox. El agente, su configuración de herramientas y la incorporación de Foundry IQ y del toolbox se realizan **manualmente en el portal**.

#### 1. Crear el agente y seleccionar el harness

1. Abrir [Microsoft Foundry](https://ai.azure.com/nextgen), activar la experiencia **New Foundry** y seleccionar el proyecto `brain`.
2. Comprobar que hay un modelo desplegado compatible con el Copilot harness, razonamiento y llamadas a herramientas. La infraestructura define `gpt-5.6-sol` con SKU Global y 425.000 TPM, sujeto a cuota y disponibilidad; confirma su compatibilidad con el agente antes de seleccionarlo. Consulta la [guía de infraestructura](infra/README.md).
3. En **Build an agent**, seleccionar **Create an agent**, indicar un nombre, mantener el modo **Text** y seleccionar **Use the Microsoft Copilot harness**. Crear el agente.
4. En el selector de modelo del agente, seleccionar un despliegue compatible y copiar el contenido de [`agent/instructions.md`](agent/instructions.md) en las instrucciones. Para usar **`gpt-5.6-sol`**, comprobar primero que aparece y es compatible con el Copilot harness en el proyecto.

El harness se selecciona al crear el agente; durante la preview inicial no se puede cambiar en un agente existente. Consultar [Copilot harness en Foundry](https://learn.microsoft.com/azure/foundry/agents/how-to/use-tools-skills-copilot-harness).

#### 2. Configurar las herramientas del harness

En **Tools → Harness tools**, configurar explícitamente:

| Herramienta | Estado |
|---|---|
| **Shell** | Activada |
| **Subagents** | Activada |
| **File system read** | Activada |
| **File system write** | Desactivada |
| **Web** | Desactivada |

Seleccionar **Done**. No añadir tampoco una herramienta de **Web search** independiente: es distinta de **Web**, que obtiene contenido de una URL.

**Shell no es de solo lectura**: puede escribir archivos o acceder a la red si el entorno lo permite, aunque **File system write** y **Web** estén desactivadas. Las instrucciones de lectura del agente tampoco constituyen una barrera de seguridad. Antes de usar el agente con datos sensibles, revisar los permisos, el aislamiento, el acceso a red y las políticas aplicables.

#### 3. Añadir Foundry IQ

En la sección **Tools** del agente, añadir manualmente la knowledge base `kb-brain` de Foundry IQ. Si se configura como MCP, usar su endpoint y una conexión de proyecto autenticada; seguir la [guía de conexión de Foundry IQ](https://learn.microsoft.com/azure/foundry/agents/how-to/foundry-iq-connect). La identidad utilizada necesita permisos de lectura en Search.

La conexión existente `search-brain` apunta al servicio de Search: no implica que la conexión MCP a la knowledge base esté creada. La infraestructura de este repositorio no crea esa conexión MCP.

#### 4. Añadir el toolbox de GitHub

En **Tools**, añadir manualmente el toolbox `brain-github`. Seleccionar su endpoint versionado y la conexión de proyecto `brain-github-tb-v<versión>` que muestra el despliegue; ambos deben corresponder a la misma versión. El toolbox expone directamente las operaciones permitidas de GitHub, sin Tool Search.

El conector utiliza OAuth gestionado y cada persona debe autorizar su propia cuenta GitHub. La configuración solicita solo operaciones de lectura, pero el scope OAuth `repo` puede conceder permisos de escritura amplios: revisar el consentimiento y validar las operaciones disponibles antes de usarlo. Los detalles están en [Toolbox GitHub MCP](infra/README.md#toolbox-github-mcp).

#### 5. Guardar y comprobar

Seleccionar **Save and start new chat** y esperar a que la nueva versión esté activa. Probar una pregunta que pueda responderse desde `kb-brain`, otra que requiera contrastar código en GitHub y un caso sin resultados. Revisar las llamadas, las fuentes y las referencias; probar también una denegación de acceso y una fuente no disponible.

En **Build → Agents → Traces**, comprobar que la ejecución genera una traza en el Application Insights conectado. Las trazas pueden contener información sensible; consultar permisos, privacidad y costes en la [guía de infraestructura](infra/README.md#trazas-del-agente).

Para llamar al toolbox, comprobar los permisos de la identidad del agente en el proyecto, además de los de la persona que lo utiliza. Revisar los requisitos de roles, consentimiento y conectividad en la documentación de Foundry.

La PoC no configura permisos documentales por usuario en el índice: las instrucciones del agente no sustituyen los controles de acceso. Antes de compartirlo, validar la identidad efectiva de cada herramienta y aislar o filtrar el contenido según corresponda. La infraestructura configura el toolbox y sus conexiones; no crea el agente ni la conexión MCP a `kb-brain`. La conectividad, el consentimiento, las aprobaciones MCP y las capacidades del harness deben comprobarse en el entorno de Foundry.

## Guía paso a paso

1. [Revisar y publicar una versión del skill](#1-publicar-una-versión-del-skill-central).
2. [Elegir cómo utilizarlo](#2-dos-maneras-de-utilizar-el-skill): localmente o mediante un workflow.
3. [Preparar GitHub Actions y las credenciales](#3-preparar-github-actions-y-credenciales).
4. [Crear, compilar y ejecutar el workflow de generación](#4-crear-el-workflow-independiente); revisar y fusionar la PR.
5. [Configurar los demás repositorios consumidores](#5-extender-a-otros-repositorios).
6. [Desplegar Azure y publicar los documentos](#7-publicar-documentos-aprobados-en-foundry-iq).
7. [Verificar la ingesta y consultar la knowledge base](#8-verificar-la-ingesta-y-consultar).

## Distribuir los skills y generar documentación en cada repositorio

El repositorio central mantiene [el skill de codebase](skills/acquire-codebase-knowledge/SKILL.md) y [el skill de relaciones](skills/map-repository-relationships/SKILL.md). Cada repositorio consumidor tiene su propio Agentic Workflow, que analiza **solo ese repositorio** y propone sus documentos mediante una PR en él.

```text
                  knowledge-base-poc
                skills + versiones aprobadas
                    │     │     │
          lectura de los skills en cada ejecución
                    │     │     │
     repositorio A        │       repositorio B
       workflow propio    │        workflow propio
       └─ PR propia       │        └─ PR propia
                   ... otros repositorios ...
```

La documentación generada permanece en cada repositorio. El repositorio central **no recibe una copia automáticamente**. Los workflows de publicación descritos en la sección 7 copian los documentos aprobados a Blob para que Foundry IQ los ingiera.

### 1. Publicar versiones de los skills centrales

1. Revisar ambos skills completos, en particular `scripts/scan.py`, las referencias, plantillas y licencia del skill de codebase, y el contrato y vocabulario del skill de relaciones.
2. Revisar los cambios locales de `knowledge-base-poc` y publicarlos en su rama principal siguiendo el proceso de PR habitual.
3. Anotar:
   - `OWNER`: organización o usuario propietario del repositorio en GitHub.
   - `SHA_CODEBASE` y `SHA_GRAFO`: SHA completos de 40 caracteres de **commits publicados de `knowledge-base-poc`** que incluyan los respectivos skills revisados. Pueden ser distintos.

Para obtener el SHA una vez situada la copia local en ese commit:

```bash
git rev-parse HEAD
```

Comprobar que cada commit existe en el remoto y es accesible para las identidades que consumirán los skills. **No usar como SHA el commit de `github/awesome-copilot`** registrado como procedencia: pertenece a otro repositorio. Los cinco workflows de la PoC fijan `SHA_CODEBASE` a `0205208ddd355a41ddf4936838748f74047f08fa` y `SHA_GRAFO` a `e58e77026e92f706a7aa1ea811523e7db49b1619`.

Al actualizar un skill, crear y aprobar una nueva versión en el repositorio central y cambiar explícitamente su SHA en los workflows consumidores mediante PRs. Mantener el SHA anterior mientras no se apruebe la actualización. Cambiar el repositorio central por sí solo no actualiza los workflows fijados a un SHA.

### 2. Dos maneras de utilizar el skill

| Uso | Cómo llega el skill | Alcance |
|---|---|---|
| Una persona en VS Code o Copilot CLI | Instalación local a nivel de usuario mediante `gh skill`, después de revisar el contenido | Disponible en ese entorno compatible para los repositorios que abra esa persona; no se instala en Actions ni en otras máquinas. |
| Workflow de un repositorio | El campo `skills:` descarga la versión central durante la ejecución | Solo para esa ejecución; no copia ni hace commit del skill en el repositorio consumidor. |

Para utilizarlo localmente se necesitan Git, Python 3.8 o superior, un agente compatible y una versión de GitHub CLI que incluya `gh skill`. Después de revisar el skill, desde la raíz de `knowledge-base-poc`:

```bash
gh skill install . acquire-codebase-knowledge --from-local --agent github-copilot --scope user
gh skill install . map-repository-relationships --from-local --agent github-copilot --scope user
```

Abrir después el repositorio que se quiere analizar y pedir al agente que utilice ambos skills. Revisar los siete documentos de `docs/codebase/`, el de `docs/graph/`, sus evidencias y las cuestiones pendientes antes de proponer una PR.

La instalación crea una copia en el entorno de usuario; revisar la versión y actualizarla expresamente cuando cambie el skill central. No se instala en Actions. Consultar [instalación de skills](https://cli.github.com/manual/gh_skill_install). Para automatización, el campo `skills:` permite fijar el SHA central; [APM](https://github.github.com/gh-aw/reference/dependencies/) ofrece otra opción para gestionar dependencias.

### 3. Preparar GitHub Actions y credenciales

Preparar cada repositorio consumidor:

1. Confirmar que GitHub Actions y los Agentic Workflows están permitidos, que existe capacidad de runners y que las políticas del repositorio permiten crear PRs. La configuración de creación de PRs de Actions puede estar restringida a nivel de organización; consultar con su administrador antes de modificarla.
2. Configurar el acceso al motor Copilot y su facturación. En repositorios de una organización elegible, el ejemplo usa `copilot-requests: write` con la facturación de la organización. En repositorios personales o si la política lo requiere, seguir la [autenticación de Copilot](https://github.github.com/gh-aw/reference/auth/) y configurar `COPILOT_GITHUB_TOKEN` según corresponda. No asumir que una licencia individual cubre el uso del workflow.
3. Si `knowledge-base-poc` es privado, crear una credencial autorizada de **solo lectura del contenido del repositorio central** y guardarla como secret de Actions `KNOWLEDGE_BASE_READ_TOKEN` en el repositorio consumidor. Puede ser un token fine-grained de una cuenta aprobada, con acceso solo al repositorio central y permiso `Contents: read`, sujeto a políticas y autorización de la organización. El `GITHUB_TOKEN` del consumidor no debe suponerse autorizado para leer otro repositorio privado.
4. Repetir la configuración del secret para cada consumidor o, si la política lo permite y están en la misma organización, usar un secret de organización limitado a los repositorios consumidores. No pegar el valor en el workflow, los documentos ni los logs. Para una solución más durable, evaluar una GitHub App instalada en el repositorio central, con lectura y rotación controlada.

Las credenciales cumplen funciones distintas: la del motor autoriza inferencia; el secret anterior permite **leer el skill central**; los permisos del job de safe outputs permiten crear la rama y la PR **en el repositorio consumidor**. Los dos primeros no deben dar permisos de escritura al repositorio central.

Para consultar la configuración de permisos de Actions en el repositorio actual:

```bash
gh api 'repos/{owner}/{repo}/actions/permissions/workflow'
```

Si la creación de PRs está restringida, revisar la configuración del repositorio y de la organización con un administrador. La opción de Actions para crear y aprobar PRs afecta a todo el repositorio y permite también aprobarlas; evaluar sus riesgos antes de habilitarla. Los jobs siguen necesitando sus permisos específicos.

### 4. Crear el workflow independiente

#### 4.1 Preparar el repositorio consumidor

Desde la raíz del repositorio consumidor, tras confirmar que es el repositorio correcto:

```bash
gh extension install github/gh-aw
gh aw init
```

La extensión se instala una vez en el entorno local; `gh aw init` modifica archivos del repositorio actual, incluidos recursos de ayuda y configuración. Revisar sus cambios antes de incorporarlos. Si ya está instalada o inicializada, no repetir innecesariamente. Ver [CLI de gh-aw](https://github.github.com/gh-aw/setup/cli/).

#### 4.2 Añadir la definición

Crear en el **repositorio consumidor** `.github/workflows/generate-codebase-knowledge.md` con el siguiente contenido. Sustituir `OWNER`, `SHA_CODEBASE` y `SHA_GRAFO` por los valores reales de la sección 1. El ejemplo supone que el repositorio central es privado y utiliza el secret indicado:

```markdown
---
on:
  workflow_dispatch:

engine: copilot

permissions:
  contents: read
  copilot-requests: write

skills:
  - skill: OWNER/knowledge-base-poc/skills/acquire-codebase-knowledge@SHA_CODEBASE
    github-token: ${{ secrets.KNOWLEDGE_BASE_READ_TOKEN }}
  - skill: OWNER/knowledge-base-poc/skills/map-repository-relationships@SHA_GRAFO
    github-token: ${{ secrets.KNOWLEDGE_BASE_READ_TOKEN }}

pre-agent-steps:
  - name: Preparar directorio de documentación
    run: mkdir -p docs/codebase docs/graph
  - name: Configurar identidad Git local
    run: |
      git config --local user.name "github-actions[bot]"
      git config --local user.email "41898282+github-actions[bot]@users.noreply.github.com"

post-steps:
  - name: Limpiar scan temporal
    if: always()
    run: rm -f -- .codebase-scan.txt

tools:
  edit:
  bash: ["python3:*", "git log:*", "git rev-parse:*", "git status:*", "ls", "cat", "rg:*"]

safe-outputs:
  report-failed-jobs: false
  create-pull-request:
    title-prefix: "[knowledge] "
    draft: true
    max: 1
    if-no-changes: ignore
    fallback-as-issue: false
    max-patch-files: 8
    allowed-files:
      - docs/codebase/STACK.md
      - docs/codebase/STRUCTURE.md
      - docs/codebase/ARCHITECTURE.md
      - docs/codebase/CONVENTIONS.md
      - docs/codebase/INTEGRATIONS.md
      - docs/codebase/TESTING.md
      - docs/codebase/CONCERNS.md
      - docs/graph/RELATIONSHIPS.md

timeout-minutes: 30
---

# Generar conocimiento del repositorio

Utiliza los skills acquire-codebase-knowledge y map-repository-relationships
instalados para esta ejecución.
Trabaja exclusivamente sobre el repositorio y commit que se han descargado.
Registra el SHA analizado mediante git rev-parse HEAD y lee los SHA de los skills
configurados en .github/workflows/generate-codebase-knowledge.md.

Sigue el skill: inspecciona el código y la configuración, ejecuta su scan desde
la raíz y mantén los siete documentos de docs/codebase/. La limpieza del scan
es la única excepción: la realiza el paso post-steps después de tu ejecución.
Usa map-repository-relationships para generar docs/graph/RELATIONSHIPS.md,
conforme a su contrato y con evidencias del código analizado. Incluye solo
relaciones respaldadas; comunica las cuestiones sin resolver en la PR, no
en el documento del grafo.
Sustenta las afirmaciones con rutas concretas y, cuando sea posible, líneas.
No infieras requisitos ni intención de negocio no confirmados.

Si falta información, márcala [TODO] o [ASK USER] en los documentos de
codebase o en la PR, no en RELATIONSHIPS.md; no esperes una respuesta
interactiva ni inventes una. Incluye las preguntas pendientes en la PR.
No incluyas el archivo temporal de scan, secretos, código ni otros archivos.
No intentes borrar el scan: lo limpiará el workflow después de tu ejecución.

Si los documentos cambian, crea una rama local y añade únicamente los ocho
archivos permitidos con git add. Haz el commit con git commit -m, sin opciones
git -c; ejecuta cada comando Git por separado. Solicita después una única PR
borrador mediante create_pull_request en este repositorio. Incluye el SHA de
código analizado, los SHA de los skills configurados, las evidencias y las
limitaciones. No hagas merge ni incluyas el scan en el commit.
Si no hay cambios, finaliza sin crear PR. Si no puedes completar el análisis,
informa del error y no solicites una PR parcial como si hubiera tenido éxito.
```

Si el repositorio central es público y la política permite usarlo sin credencial, se pueden quitar las líneas `github-token`. Si es privado, mantener la autenticación explícita en ambos skills. Para usar una GitHub App en vez de un token, consultar la sintaxis `skills[].github-app` en la [referencia de `skills:`](https://github.github.com/gh-aw/reference/frontmatter/#frontmatter-skills-skills).

`allowed-files` limita los archivos que el safe output puede incluir en la PR; no garantiza que estén completos ni que el análisis o el contenido sean correctos. Las instrucciones de no publicar resultados parciales tampoco son una validación determinista: revisar la PR y el estado de la ejecución. `python3:*` permite ejecutar Python con argumentos arbitrarios dentro del entorno del agente: revisar ese riesgo, el runner, la red y los scripts, y usar solo datos y entornos aprobados. No dar al agente acceso indiscriminado a secretos o redes.

`pre-agent-steps` crea el directorio y configura la identidad Git local antes de iniciar el agente. `post-steps` elimina el scan después de la ejecución del agente, incluso si falla; el agente debe excluirlo del commit. Estos pasos se ejecutan en el runner, fuera del sandbox del agente: revisar su código y utilizar ramas de confianza. No se concede `rm` al agente. `create-pull-request` habilita los comandos Git necesarios para preparar el commit; la publicación sigue gestionada por safe outputs.

La activación instala el skill, pero eso **no demuestra que el agente lo haya utilizado**. Revisar los logs y, cuando esté disponible, la evidencia `agbom.skills` / `loadStatus` de la ejecución. Si no se carga o falla el scan, investigar antes de confiar en los documentos.

#### 4.3 Compilar y publicar el workflow

En la raíz del mismo repositorio consumidor:

```bash
gh aw compile generate-codebase-knowledge
```

Revisar tanto `.github/workflows/generate-codebase-knowledge.md` como el `.lock.yml` generado, la configuración creada por `gh aw init` y cualquier permiso adicional. El compilador puede advertir que `KNOWLEDGE_BASE_READ_TOKEN` es un secret restringido nuevo; revisar su uso, las acciones y la red, documentar la revisión en la PR y seguir el mecanismo de aprobación de la organización. No aprobar automáticamente todos los cambios. Proponer los archivos en una PR de configuración y fusionarla según las políticas del repositorio. No ejecutar el workflow desde cambios locales aún no publicados.

`workflow_dispatch` necesita que el workflow compilado esté registrado en la rama predeterminada. Abrir **Actions → generate-codebase-knowledge → Run workflow**, seleccionar la rama deseada y ejecutarlo. La PR de documentación se dirigirá a la rama base que corresponda a la ejecución; para la primera prueba seleccionar la rama principal y comprobarla antes de fusionar.

#### 4.4 Validar la ejecución

1. Confirmar en Actions que la descarga de ambos skills y el motor han funcionado, y que se han usado los commits centrales esperados.
2. Confirmar que el agente ha utilizado ambos skills, ejecutado el scan y documentado el SHA del código analizado.
3. Revisar que la PR sea del mismo repositorio, contenga únicamente los ocho documentos permitidos y cite evidencias reales, incluidos tipos, dirección e identidad de cada relación. Comprobar la ausencia de `.codebase-scan.txt`, secretos y artefactos generados.
4. Revisar el contenido y resolver las preguntas con los responsables. Aprobar y fusionar manualmente solo si cumple los criterios de la PoC.
5. Repetir sin cambios de código en una ejecución posterior: si no hay cambios de documentación, no debe abrir una PR vacía. Una diferencia genuina producida por el agente puede necesitar revisión; no asumir determinismo.

Si la ejecución falla, revisar la pestaña Actions: acceso al SHA y al repositorio central, secret autorizado, disponibilidad del motor, políticas de creación de PR, herramientas del runner y logs. No compensar un fallo concediendo permisos de escritura innecesarios.

### 5. Extender a otros repositorios

Repetir la configuración de las secciones 3 y 4 en cada repositorio consumidor. Cada ejecución solicita como máximo una PR **en ese mismo repositorio**. Las ejecuciones son independientes: el fallo de una no impide lanzar otra, aunque compartan cuotas, runners, credenciales o límites de la organización.

La definición puede copiarse entre repositorios, revisando cada PR. También se puede mantener un workflow compartido y distribuirlo con `gh aw add` o imports; eso requiere instalar o actualizar los archivos necesarios en los consumidores, fijar versiones y revisar permisos. Compartir la definición no propaga cambios automáticamente.

### 6. Frecuencia de generación

La definición de ejemplo se ejecuta manualmente. Para configurar una ejecución automática:

- Evaluar un trigger en cambios relevantes de la rama principal, excluyendo documentación generada y otros cambios que no afecten al conocimiento. Evitar el bucle cuando se fusione una PR de documentación.
- Agrupar cambios y limitar concurrencia, frecuencia y presupuesto; reconciliar ejecuciones fallidas o eventos perdidos.
- Medir duración, inferencia, uso de runners, PRs y tiempo de revisión. Una ejecución agrupada o programada puede ser más apropiada que una por push.

El skill original realiza un análisis completo y genera siete documentos; un proceso verdaderamente incremental requiere diseñarse y validarse aparte.

### 7. Publicar documentos aprobados en Foundry IQ

1. Revisar los [requisitos de infraestructura](infra/README.md#requisitos), autenticarse en Azure y GitHub y seleccionar la suscripción. Desde `infra/`, desplegar los recursos:

   ```bash
   python3 deploy.py <nombre-resource-group>
   ```

   El despliegue prepara `ks-github` y `kb-brain`, y además `ks-graph` y `kb-brain-graph`. Para el grafo requiere despliegues existentes de `gpt-5` y `text-embedding-3-large`. Revisa cambios en recursos existentes, permisos y costes en la [guía de infraestructura](infra/README.md).
2. Desde `infra/`, configurar las variables de Actions de cada repositorio consumidor:

   ```bash
   python3 configure-repo.py OWNER/REPOSITORIO --resource-group <nombre-resource-group> --storage-account <cuenta-documental>
   ```

   El script utiliza la suscripción activa y busca la aplicación publicadora por nombre. Deduce la cuenta `stgraph...` de `stbrain...`; para otros nombres indica `--graph-storage-account <cuenta-grafo>`. Los valores existentes diferentes solo se sobrescriben con `--overwrite`. El script no crea ni valida la federación OIDC ni los permisos de Storage.
3. Incorporar los workflows actualizados a cada repositorio consumidor. El workflow usa GitHub OIDC y necesita las variables configuradas y el rol **Storage Blob Data Contributor** en ambos contenedores.
4. Generar, revisar y fusionar la documentación en `main`. Un cambio bajo `docs/codebase/` o `docs/graph/` activa la publicación; también puede ejecutarse manualmente desde Actions en `main`. Comprobar el resultado.

El workflow publica únicamente `ARCHITECTURE.md`, `CONVENTIONS.md`, `INTEGRATIONS.md`, `STACK.md` y `STRUCTURE.md`, bajo `<propietario>/<repositorio>/<archivo>.md`. Los cambios de `CONCERNS.md`, `TESTING.md` u otros archivos de `docs/codebase/` también lo activan, pero esos archivos no se publican. En cada ejecución se sobrescriben los cinco blobs permitidos presentes, aunque su contenido no haya cambiado; si falta un archivo permitido, se elimina su blob. La cabecera indica la rama que publica el documento, no necesariamente la versión de código analizada: esa versión se conserva en el propio documento.

También publica exclusivamente `docs/graph/RELATIONSHIPS.md` en `graph-knowledge/github/<propietario>/<repositorio>/RELATIONSHIPS.md`. Si falta, elimina solo ese blob. La política de soft delete de la fuente de grafo está configurada, pero la retirada efectiva de relaciones y la baja de repositorios aún deben probarse. Ver la [ontología y guía de grafo](infra/README.md#entity-graph-y-ontología).

Al migrar desde el prefijo anterior `<repositorio>/`, el workflow no elimina los blobs antiguos. Su limpieza es manual y debe limitarse a los prefijos antiguos que correspondan.

### 8. Verificar la ingesta y consultar

1. Comprobar los blobs publicados, sustituyendo los valores por la cuenta, el propietario y el nombre real del repositorio:

   ```bash
   az storage blob list \
     --account-name <cuenta-storage> \
     --container-name github-knowledge \
     --prefix <propietario>/<repositorio>/ \
     --auth-mode login \
     --query "[].name" \
     --output table
   ```
2. Revisar en Azure AI Search el estado y los errores del indexador generado por `ks-github` y comprobar el contenido del índice. La fuente lee el contenedor completo; los prefijos son directorios virtuales y no requieren una fuente por repositorio. La ingesta es asíncrona y el intervalo configurado es de una hora.
3. Con una identidad autorizada, enviar una consulta `retrieve` a `kb-brain` y comprobar los resultados y referencias. Consultar [cómo recuperar información de una knowledge base](https://learn.microsoft.com/azure/search/agentic-retrieval-how-to-retrieve). La configuración usa extracción mínima y resultados extractivos, sin modelo de embeddings ni síntesis de respuestas.

La infraestructura no configura detección de borrados para el índice. Aunque el workflow elimine un blob, su contenido puede seguir apareciendo en los resultados hasta reconciliar el índice o establecer y validar una estrategia de borrado compatible. Revisa también los límites de acceso, red y costes en la [guía de infraestructura](infra/README.md#seguridad-y-costes).

### Troubleshooting

| Síntoma | Causa posible y solución |
|---|---|
| `workflow ... not found in local .github/workflows` | Comprobar que el archivo Markdown está en `.github/workflows/` del repositorio actual y ejecutar `gh aw compile` desde su raíz. |
| No se pueden crear los documentos porque falta `docs/codebase/` | Si el agente no tiene permiso para ejecutar `mkdir`, preparar el directorio con `pre-agent-steps`, como en la plantilla. |
| Se deniega la eliminación de `.codebase-scan.txt` | No ampliar la allowlist de `rm` indiscriminadamente. La plantilla excluye el scan del commit y lo elimina con un `post-steps` determinista. |
| Se deniega el commit del agente | Revisar en los logs el comando y los permisos efectivos. La plantilla configura la identidad Git en `pre-agent-steps` y pide usar `git add` y `git commit -m` por separado, sin `git -c`. |
| GitHub rechaza la creación de la PR | Revisar los permisos del job y la configuración de Actions de la sección 3. Puede crearse una issue de revisión ante un error de permisos incluso con `fallback-as-issue: false`; revisar la rama y los logs antes de abrir una PR manual. |
| Se deniegan `java` o `mvn` | La ejecución no interactiva no puede pedir aprobación. Si solo se genera documentación, registrar que las pruebas no se ejecutaron; autorizar comandos adicionales únicamente si son necesarios y tras revisar sus riesgos. |

`report_incomplete` indica que el agente no completó la tarea, aunque su job aparezca como satisfactorio. Consultar el motivo en los logs o con `gh aw audit ID_EJECUCION` y verificar el resultado real. Tras cambiar el workflow, volver a compilar y publicar tanto el Markdown como el `.lock.yml`.

### Referencias

- [Frontmatter: `skills:`](https://github.github.com/gh-aw/reference/frontmatter/#frontmatter-skills-skills), [herramientas](https://github.github.com/gh-aw/reference/tools/) y [safe outputs para PR](https://github.github.com/gh-aw/reference/safe-outputs-pull-requests/).
- [Crear un Agentic Workflow](https://github.github.com/gh-aw/setup/creating-workflows/), [autenticación](https://github.github.com/gh-aw/reference/auth/) y [triggers](https://github.github.com/gh-aw/reference/triggers/).
- [Agent skills](https://docs.github.com/en/copilot/concepts/customizations/agent-skills) y [dependencias APM](https://github.github.com/gh-aw/reference/dependencies/).
