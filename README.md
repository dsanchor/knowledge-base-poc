# knowledge-base-poc

Repositorio central de recursos compartidos para la PoC de conocimiento de los cinco servicios Java.

No incorporar nombres de organizaciones cliente, datos de clientes ni referencias a proyectos reales o potenciales en este repositorio ni en la documentación generada.

## Contenido

- [`skills/acquire-codebase-knowledge/`](skills/acquire-codebase-knowledge/): copia completa del skill, incluidos sus scripts, referencias y siete plantillas.
- [`LICENSE`](skills/acquire-codebase-knowledge/LICENSE): licencia MIT original del skill y del repositorio de procedencia.
- [Distribución del skill y workflow por repositorio](#distribuir-el-skill-y-generar-documentación-en-cada-repositorio): guía para compartir una versión y generar una PR independiente en cada servicio.
- [Infraestructura de conocimiento](infra/README.md): despliegue de Blob Storage, Foundry y Foundry IQ.
- Workflows `publish-codebase-docs.yml` en los cinco repositorios de servicio: publican los documentos aprobados en el Blob compartido para Foundry IQ.

El skill procede de [github/awesome-copilot](https://github.com/github/awesome-copilot/tree/72b50b3a8e3730d0d4f715cb8202740894414f74/skills/acquire-codebase-knowledge), commit `72b50b3a8e3730d0d4f715cb8202740894414f74`, versión `1.3` según su `SKILL.md`. Los archivos del skill se han copiado sin modificar; la licencia se ha añadido junto a ellos.

La copia está publicada; su revisión y aprobación están pendientes de verificar. Revisar los scripts y los permisos del entorno antes de ejecutarlos. Compartir este repositorio no instala el skill automáticamente en los otros repositorios ni en los runners de GitHub Actions.

## Primera prueba manual

Se necesitan Git, Python 3.8 o superior, un agente compatible y una versión de GitHub CLI que incluya `gh skill`. Tras revisar la copia, desde la raíz de este repositorio se puede instalar para el usuario local:

```bash
gh skill install . acquire-codebase-knowledge --from-local --agent github-copilot --scope user
```

El comando modifica los skills del usuario local; no se ha ejecutado como parte de la preparación del repositorio. La copia instalada no se actualiza automáticamente cuando cambia este repositorio.

Después, abrir `payment-orchestrator` en el agente y pedirle que utilice `acquire-codebase-knowledge` para documentar el repositorio. Revisar los siete archivos generados en `docs/codebase/`, sus evidencias y los puntos `[TODO]` y `[ASK USER]` antes de proponer una PR.

## Pendiente

La generación de documentos y el workflow central de Agentic Workflows todavía no se han ejecutado. Los cinco repositorios de servicio incluyen un workflow de GitHub Actions que, después de cambios en `main`, publica en `github-knowledge` solo `ARCHITECTURE.md`, `CONVENTIONS.md`, `INTEGRATIONS.md`, `STACK.md` y `STRUCTURE.md`, con el prefijo `<repositorio>/`. `CONCERNS.md` y `TESTING.md` quedan excluidos. La autenticación OIDC, los valores de configuración de GitHub y el despliegue de Azure deben completarse antes de que pueda ejecutarse correctamente; consulta [Infraestructura de conocimiento](infra/README.md).

No hay un documento funcional adicional dentro del contrato del skill original.

## Distribuir el skill y generar documentación en cada repositorio

### Objetivo

El repositorio central mantiene una única copia del [skill](skills/acquire-codebase-knowledge/SKILL.md). Cada repositorio consumidor tiene su propio Agentic Workflow, que analiza **solo ese repositorio** y propone sus documentos mediante una PR en él.

```text
                  knowledge-base-poc
                skill + versión aprobada
                    │     │     │
          lectura del skill en cada ejecución
                    │     │     │
     repositorio A        │       repositorio B
       workflow propio    │        workflow propio
       └─ PR propia       │        └─ PR propia
                   ... otros repositorios ...
```

La documentación generada permanece en cada repositorio. El repositorio central **no recibe una copia automáticamente**. Los workflows de publicación descritos en la sección 7 copian los documentos aprobados a Blob para que Foundry IQ los ingiera.

No incorporar nombres de organizaciones cliente, datos de clientes ni referencias a proyectos reales o potenciales en los repositorios o en sus documentos generados. Revisar también las PRs y sus descripciones.

### 1. Publicar una versión del skill central

1. Revisar el skill completo, en particular `scripts/scan.py`, sus referencias, plantillas y licencia.
2. Revisar los cambios locales de `knowledge-base-poc` y publicarlos en su rama principal siguiendo el proceso de PR habitual.
3. Anotar:
   - `OWNER`: organización o usuario propietario del repositorio en GitHub.
   - `SHA_CENTRAL`: SHA completo de 40 caracteres de un **commit publicado de `knowledge-base-poc`** que incluya el skill revisado.

Para obtener el SHA una vez situada la copia local en ese commit:

```bash
git rev-parse HEAD
```

Comprobar que ese commit también existe en el remoto y es accesible para las identidades que consumirán el skill. **No usar como `SHA_CENTRAL` el commit de `github/awesome-copilot`** registrado como procedencia en el README: pertenece a otro repositorio.

Al actualizar el skill, crear y aprobar una nueva versión en el repositorio central y cambiar explícitamente el SHA de los workflows consumidores mediante PRs. Mantener el SHA anterior mientras no se apruebe la actualización. Cambiar el repositorio central por sí solo no actualiza los workflows fijados a un SHA.

### 2. Dos maneras de utilizar el skill

| Uso | Cómo llega el skill | Alcance |
|---|---|---|
| Una persona en VS Code o Copilot CLI | Instalación local a nivel de usuario mediante `gh skill`, después de revisar el contenido | Disponible en ese entorno compatible para los repositorios que abra esa persona; no se instala en Actions ni en otras máquinas. |
| Workflow de un repositorio | El campo `skills:` descarga la versión central durante la ejecución | Solo para esa ejecución; no copia ni hace commit del skill en el repositorio consumidor. |

Para la prueba local, desde la raíz de `knowledge-base-poc`:

```bash
gh skill install . acquire-codebase-knowledge --from-local --agent github-copilot --scope user
```

Es una copia en el entorno de usuario; revisar la versión y actualizarla expresamente cuando cambie el skill central. No confundirla con la instalación del workflow. El comando requiere una versión de `gh` que incluya `gh skill`; consultar [instalación de skills](https://cli.github.com/manual/gh_skill_install).

Como alternativa se puede copiar el skill a cada repositorio, pero se multiplican las copias y su mantenimiento. Para la automatización se recomienda probar primero `skills:` con el SHA central; [APM](https://github.github.com/gh-aw/reference/dependencies/) es otra opción si después se necesitan paquetes y dependencias más complejos.

### 3. Preparar GitHub Actions y credenciales

Preparar cada repositorio consumidor:

1. Confirmar que GitHub Actions y los Agentic Workflows están permitidos, que existe capacidad de runners y que las políticas del repositorio permiten crear PRs. La configuración de creación de PRs de Actions puede estar restringida a nivel de organización; consultar con su administrador antes de modificarla.
2. Configurar el acceso al motor Copilot y su facturación. En repositorios de una organización elegible, el ejemplo usa `copilot-requests: write` con la facturación de la organización. En repositorios personales o si la política lo requiere, seguir la [autenticación de Copilot](https://github.github.com/gh-aw/reference/auth/) y configurar `COPILOT_GITHUB_TOKEN` según corresponda. No asumir que una licencia individual cubre el uso del workflow.
3. Si `knowledge-base-poc` es privado, crear una credencial autorizada de **solo lectura del contenido del repositorio central** y guardarla como secret de Actions `KNOWLEDGE_BASE_READ_TOKEN` en el repositorio consumidor. Puede ser un token fine-grained de una cuenta aprobada, con acceso solo al repositorio central y permiso `Contents: read`, sujeto a políticas y autorización de la organización. El `GITHUB_TOKEN` del consumidor no debe suponerse autorizado para leer otro repositorio privado.
4. Repetir la configuración del secret para cada consumidor o, si la política lo permite y están en la misma organización, usar un secret de organización limitado a los repositorios consumidores. No pegar el valor en el workflow, los documentos ni los logs. Para una solución más durable, evaluar una GitHub App instalada en el repositorio central, con lectura y rotación controlada.

Las credenciales cumplen funciones distintas: la del motor autoriza inferencia; el secret anterior permite **leer el skill central**; los permisos del job de safe outputs permiten crear la rama y la PR **en el repositorio consumidor**. Los dos primeros no deben dar permisos de escritura al repositorio central.

Para consultar y, con autorización de administración, habilitar mediante CLI la creación de PRs por Actions en el repositorio actual:

```bash
gh api 'repos/{owner}/{repo}/actions/permissions/workflow'
gh api --method PUT 'repos/{owner}/{repo}/actions/permissions/workflow' \
  -F can_approve_pull_request_reviews=true
gh api 'repos/{owner}/{repo}/actions/permissions/workflow'
```

La opción afecta a todo el repositorio y permite también aprobar PRs; revisar el riesgo y las políticas de organización antes de habilitarla. No modifica los permisos por defecto del token. Los jobs de publicación siguen necesitando permisos específicos.

### 4. Crear el workflow independiente

#### 4.1 Preparar el repositorio consumidor

Desde la raíz del repositorio consumidor, tras confirmar que es el repositorio correcto:

```bash
gh extension install github/gh-aw
gh aw init
```

La extensión se instala una vez en el entorno local; `gh aw init` modifica archivos del repositorio actual, incluidos recursos de ayuda y configuración. Revisar sus cambios antes de incorporarlos. Si ya está instalada o inicializada, no repetir innecesariamente. Ver [CLI de gh-aw](https://github.github.com/gh-aw/setup/cli/).

#### 4.2 Añadir la definición

Crear en el **repositorio consumidor** `.github/workflows/generate-codebase-knowledge.md` con el siguiente contenido. Sustituir `OWNER` y `SHA_CENTRAL` por los valores reales de la sección 1. El ejemplo supone que el repositorio central es privado y utiliza el secret indicado:

```markdown
---
on:
  workflow_dispatch:

engine: copilot

permissions:
  contents: read
  copilot-requests: write

skills:
  - skill: OWNER/knowledge-base-poc/skills/acquire-codebase-knowledge@SHA_CENTRAL
    github-token: ${{ secrets.KNOWLEDGE_BASE_READ_TOKEN }}

pre-agent-steps:
  - name: Preparar directorio de documentación
    run: mkdir -p docs/codebase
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
    max-patch-files: 7
    allowed-files:
      - docs/codebase/STACK.md
      - docs/codebase/STRUCTURE.md
      - docs/codebase/ARCHITECTURE.md
      - docs/codebase/CONVENTIONS.md
      - docs/codebase/INTEGRATIONS.md
      - docs/codebase/TESTING.md
      - docs/codebase/CONCERNS.md

timeout-minutes: 30
---

# Generar conocimiento del repositorio

Utiliza el skill acquire-codebase-knowledge instalado para esta ejecución.
Trabaja exclusivamente sobre el repositorio y commit que se han descargado.
Registra el SHA analizado mediante git rev-parse HEAD y lee el SHA del skill
configurado en .github/workflows/generate-codebase-knowledge.md.

Sigue el skill: inspecciona el código y la configuración, ejecuta su scan desde
la raíz y mantén los siete documentos de docs/codebase/. La limpieza del scan
es la única excepción: la realiza el paso post-steps después de tu ejecución.
Sustenta las afirmaciones con rutas concretas y, cuando sea posible, líneas.
No infieras requisitos ni intención de negocio no confirmados.
No incluyas nombres de organizaciones cliente, datos de clientes ni referencias
a proyectos reales o potenciales. Describe solo el código y su dominio ficticio.

Si falta información, márcala [TODO] o [ASK USER]; no esperes una respuesta
interactiva ni inventes una. Incluye las preguntas pendientes en la PR.
No incluyas el archivo temporal de scan, secretos, código ni otros archivos.
No intentes borrar el scan: lo limpiará el workflow después de tu ejecución.

Si los documentos cambian, crea una rama local y añade únicamente los siete
archivos permitidos con git add. Haz el commit con git commit -m, sin opciones
git -c; ejecuta cada comando Git por separado. Solicita después una única PR
borrador mediante create_pull_request en este repositorio. Incluye el SHA de
código analizado, el SHA del skill configurado, las evidencias y las
limitaciones. No hagas merge ni incluyas el scan en el commit.
Si no hay cambios, finaliza sin crear PR. Si no puedes completar el análisis,
informa del error y no solicites una PR parcial como si hubiera tenido éxito.
```

Si el repositorio central es público y la política permite usarlo sin credencial, se puede quitar la línea `github-token`. Si es privado, mantener la autenticación explícita. Para usar una GitHub App en vez de un token, consultar la sintaxis `skills[].github-app` en la [referencia de `skills:`](https://github.github.com/gh-aw/reference/frontmatter/#frontmatter-skills-skills).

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

#### 4.4 Validar la primera ejecución

1. Confirmar en Actions que la descarga del skill y el motor han funcionado, y que se ha usado el commit central esperado.
2. Confirmar que el agente ha utilizado el skill, ejecutado su scan y documentado el SHA del código analizado.
3. Revisar que la PR sea del mismo repositorio, contenga únicamente los siete documentos permitidos y cite evidencias reales. Comprobar la ausencia de `.codebase-scan.txt`, secretos y artefactos generados.
4. Revisar el contenido y resolver las preguntas con los responsables. Aprobar y fusionar manualmente solo si cumple los criterios de la PoC.
5. Repetir sin cambios de código en una ejecución posterior: si no hay cambios de documentación, no debe abrir una PR vacía. Una diferencia genuina producida por el agente puede necesitar revisión; no asumir determinismo.

Si la ejecución falla, revisar la pestaña Actions: acceso al SHA y al repositorio central, secret autorizado, disponibilidad del motor, políticas de creación de PR, herramientas del runner y logs. No compensar un fallo concediendo permisos de escritura innecesarios.

### 5. Extender a otros repositorios

Repetir la configuración de las secciones 3 y 4 en cada repositorio consumidor. Cada ejecución solicita como máximo una PR **en ese mismo repositorio**. Las ejecuciones son independientes: el fallo de una no impide lanzar otra, aunque compartan cuotas, runners, credenciales o límites de la organización.

La definición puede copiarse inicialmente entre repositorios, revisando cada PR. Más adelante se puede mantener un workflow compartido y distribuirlo con `gh aw add` o imports; eso requiere instalar o actualizar los archivos necesarios en los consumidores, fijar versiones y revisar permisos. Compartir la definición no propaga cambios automáticamente.

### 6. ¿Cada push?

**No al principio.** Tras validar la ejecución manual en los repositorios objetivo:

- Evaluar un trigger en cambios relevantes de la rama principal, excluyendo documentación generada y otros cambios que no afecten al conocimiento. Evitar el bucle cuando se fusione una PR de documentación.
- Agrupar cambios y limitar concurrencia, frecuencia y presupuesto; reconciliar ejecuciones fallidas o eventos perdidos.
- Medir duración, inferencia, uso de runners, PRs y tiempo de revisión. Una ejecución agrupada o programada puede ser más apropiada que una por push.

El skill original realiza un análisis completo y genera siete documentos; un proceso verdaderamente incremental requiere diseñarse y validarse aparte.

### 7. Publicar documentos aprobados en Foundry IQ

Cada uno de los cinco repositorios de servicio publica en el mismo contenedor, bajo el prefijo `<repositorio>/`. Cualquier cambio bajo `docs/codebase/` en `main` activa el workflow; también se puede ejecutar manualmente desde Actions en `main`. La allowlist de publicación sigue limitada a `ARCHITECTURE.md`, `CONVENTIONS.md`, `INTEGRATIONS.md`, `STACK.md` y `STRUCTURE.md`, por lo que `CONCERNS.md`, `TESTING.md` y otros archivos del directorio nunca se suben. La ruta en Blob es `<repositorio>/<archivo>.md`, sin el prefijo `docs/codebase/`.

El workflow usa GitHub OIDC y requiere las variables de Azure y el rol **Storage Blob Data Contributor** limitado al contenedor. Foundry IQ lee el contenedor completo; los prefijos por repositorio son directorios virtuales válidos en Blob y no requieren una fuente separada por repositorio. El refresco del indexador es horario, así que los cambios pueden tardar en aparecer. Consulta [Infraestructura de conocimiento](infra/README.md) para configurar la identidad, los permisos y las variables.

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
