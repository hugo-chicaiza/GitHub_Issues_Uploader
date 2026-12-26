# Guía para una próxima carga

## 1. Preparar la máquina (una sola vez)

```bash
git clone https://github.com/hugo-chicaiza/GitHub_Issues_Uploader.git
cd GitHub_Issues_Uploader
gh auth login
gh auth refresh -s project
```

## 2. Preparar el destino en GitHub

1. Crea (o elige) el repositorio donde irán los issues.
2. Crea el Project y anota su número: está al final de la URL (`.../projects/<número>`).
3. En el campo `Status` del Project, comprueba que exista la opción que pondrás en `estado_inicial`
   (si no quieres asignar estado, deja `""`).

Los campos `Start date`, `Target date`, `Módulo` y `Sprint` se crean solos si faltan.

## 3. Configurar

```bash
cp config.example.json config.json
```

Edita `owner`, `repo`, `project`, `etiqueta`, `marcador` y `sprints`.
En `sprints` deben estar todos los que uses en el backlog.

## 4. Escribir el backlog

Crea `backlog.json` a partir de `backlog.example.json`. Orden obligatorio: primero el padre, después sus hijos.
Cada `key` debe ser única y no cambiar nunca.

Puedes pedirle a un asistente de IA que lo genere con una instrucción como:

> Convierte esta planificación en un JSON con el formato de `backlog.example.json`.
> Niveles: modulo, issue y subissue. El padre va antes que sus hijos. Claves únicas y estables.

Revisa el resultado antes de cargarlo.

## 5. Cargar

```bash
python cargar.py dry          # valida el JSON y la configuración, no escribe
python cargar.py run ACC      # prueba con un solo módulo
python cargar.py check        # compara con GitHub
python cargar.py run          # carga el resto
python cargar.py check
```

Tras probar un solo módulo, `check` marcará como `falta` los módulos que aún no cargaste.
Revisa en GitHub ese primer módulo antes de cargar todo.

## 6. Cambiar algo después

Edita `backlog.json` y vuelve a ejecutar `run`: actualiza títulos, cuerpos, fechas, sprint y padre
sin duplicar. Quitar un elemento del JSON **no** borra ni cierra su issue.

## 7. Si algo falla

| Síntoma | Qué hacer |
|---|---|
| Se corta a mitad | Ejecuta `run` otra vez: continúa donde quedó. |
| Muestra `espera ...s` | Es el límite de GitHub; déjalo correr. |
| `El project no tiene el estado ...` | Corrige `estado_inicial` o crea esa opción. |
| `Faltan opciones de Sprint` | Añádelas al campo `Sprint` del Project. |
| Error de permisos o scopes | `gh auth refresh -s project` |
| Perdiste el archivo `*.estado.json` | Usa la misma `etiqueta` y `marcador` y ejecuta `run`: reconoce lo ya creado. |

## 8. Guarda tus datos

`config.json`, `backlog.json` y `*.estado.json` no se versionan aquí. Cópialos a un lugar privado
si quieres conservarlos, sobre todo `backlog.json`, `etiqueta` y `marcador`.
