# knowledge-base-poc

Repositorio central de recursos compartidos para la PoC de conocimiento de los cinco servicios Java.

No incorporar nombres de organizaciones cliente, datos de clientes ni referencias a proyectos reales o potenciales en este repositorio ni en la documentación generada.

## Contenido

- [`skills/acquire-codebase-knowledge/`](skills/acquire-codebase-knowledge/): copia completa del skill, incluidos sus scripts, referencias y siete plantillas.
- [`LICENSE`](skills/acquire-codebase-knowledge/LICENSE): licencia MIT original del skill y del repositorio de procedencia.
- [Distribución del skill y workflow por repositorio](docs/distribucion-y-workflow.md): guía para compartir una versión y generar una PR independiente en cada servicio.

El skill procede de [github/awesome-copilot](https://github.com/github/awesome-copilot/tree/72b50b3a8e3730d0d4f715cb8202740894414f74/skills/acquire-codebase-knowledge), commit `72b50b3a8e3730d0d4f715cb8202740894414f74`, versión `1.3` según su `SKILL.md`. Los archivos del skill se han copiado sin modificar; la licencia se ha añadido junto a ellos.

La copia local todavía debe revisarse, aprobarse y publicarse mediante el proceso Git habitual. Revisar los scripts y los permisos del entorno antes de ejecutarlos. Compartir este repositorio no instala el skill automáticamente en los otros repositorios ni en los runners de GitHub Actions.

## Primera prueba manual

Se necesitan Git, Python 3.8 o superior, un agente compatible y una versión de GitHub CLI que incluya `gh skill`. Tras revisar la copia, desde la raíz de este repositorio se puede instalar para el usuario local:

```bash
gh skill install . acquire-codebase-knowledge --from-local --agent github-copilot --scope user
```

El comando modifica los skills del usuario local; no se ha ejecutado como parte de la preparación del repositorio. La copia instalada no se actualiza automáticamente cuando cambia este repositorio.

Después, abrir `payment-orchestrator` en el agente y pedirle que utilice `acquire-codebase-knowledge` para documentar el repositorio. Revisar los siete archivos generados en `docs/codebase/`, sus evidencias y los puntos `[TODO]` y `[ASK USER]` antes de proponer una PR.

## Pendiente

La generación de documentos, el workflow central, la autenticación entre repositorios y la ingesta en Foundry IQ todavía no están configurados. No hay un documento funcional adicional dentro del contrato del skill original.
