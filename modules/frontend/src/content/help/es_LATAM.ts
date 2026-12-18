import { MODULE_ACCESS } from "@/lib/modules";

import type { HelpContent } from "./types";

export const help_es: HelpContent = {
  modules: {
    "getting-started": {
      title: "Primeros pasos",
      summary:
        "Cómo iniciar sesión, moverte por la bancada, elegir una ubicación de trabajo, buscar, cambiar el idioma y entender qué roles habilitan cada módulo.",
      audience: "Todas las personas. Léelo primero.",
      sections: [
        {
          id: "overview",
          title: "Qué hace VetPharma Track",
          blocks: [
            {
              kind: "p",
              text: "VetPharma Track controla alimento, medicamentos, vacunas e insumos en una operación porcina — desde el ingreso de cerdas hasta la carga. Cada movimiento de stock (recepción, consumo, transferencia, corrección) se escribe en un libro de solo anexado. Las existencias siempre se calculan desde ese libro; nadie escribe un saldo a mano.",
            },
            {
              kind: "list",
              items: [
                "Arma granjas y almacenamiento en `Ubicaciones`.",
                "Registra proveedores en `Proveedores` y define productos en `Catálogo`.",
                "Solicita, ordena y recibe mercancía en `Compras` — es la única forma de que el stock entre a una tolva.",
                "Registra el uso en `Consumir`, mueve lotes completos en `Transferencias` y corrige errores en `Correcciones de libro`.",
                "Controla reabastecimientos en `Reposición`, autorizaciones veterinarias en `Cumplimiento` y recetas de planta en `Planta de alimento`.",
                "Sigue tendencias y alertas en el `Panel`.",
              ],
            },
            {
              kind: "note",
              tone: "tip",
              text: "Cada título de módulo tiene un botón redondo `?` al lado. Haz clic para ir directo a la página de ese módulo en este manual. La entrada `Manual de usuario` de la barra lateral siempre te regresa al índice.",
            },
          ],
        },
        {
          id: "sign-in",
          title: "Iniciar y cerrar sesión",
          blocks: [
            {
              kind: "p",
              text: "El inicio de sesión empieza por el correo. La organización se elige solo después de aceptar la contraseña (y un código de autenticador, si la cuenta lo exige). El selector de idioma de la página de acceso funciona antes de entrar.",
            },
            {
              kind: "steps",
              items: [
                "Abre la dirección de la bancada que te dio tu administrador. Llegas a `Iniciar sesión`.",
                "Escribe tu `Correo` laboral y haz clic en `Continuar`.",
                "Escribe tu `Contraseña`. Mantén pulsado el botón del ojo (`Mantén pulsado para ver la contraseña`) para revisar lo escrito; se oculta al soltar. Haz clic en `Iniciar sesión`. Usa `Volver` para cambiar el correo.",
                "Si la cuenta lo exige, escribe el `Código del autenticador`: los 6 dígitos de tu app de autenticación. Haz clic en `Verificar`.",
                "En `Elige una organización`, haz clic en la organización (el código aparece bajo el nombre). Entras al Panel, o a la página que intentabas abrir.",
              ],
            },
            {
              kind: "p",
              text: "Si este host los permite, `Continuar con Google` y `Continuar con GitHub` aparecen bajo `o` en el paso del correo. Desaparecen al pasar a la contraseña.",
            },
            { kind: "subheading", text: "Solicitar acceso a otra organización" },
            {
              kind: "p",
              text: "En `Elige una organización`, abre `Solicitar acceso a otra organización`. Escribe el `Código de la organización` exacto que te dieron — no hay búsqueda ni sugerencias — y un `Mensaje (opcional)` de hasta 500 caracteres. Haz clic en `Enviar solicitud`. La respuesta es siempre la misma: si esa organización existe y acepta solicitudes, se avisa a sus administradores. La página no dice si el código era válido. `Ocultar solicitud de acceso` cierra el formulario. `Cerrar sesión` en esta página termina el acceso sin entrar a una organización.",
            },
            {
              kind: "note",
              tone: "note",
              text: "Algunos hosts muestran `Inicio de sesión de plataforma` en lugar del formulario de correo. Esa dirección espera una sesión de acceso en el borde. Usa `Continuar a elegir la organización` cuando esa sesión exista. No hay dónde pegar un token.",
            },
            {
              kind: "p",
              text: "La sesión se guarda en una cookie segura del navegador. Cuando expira, cualquier página te envía a `Iniciar sesión`.",
            },
            {
              kind: "p",
              text: "Para salir, haz clic en `Cerrar sesión` al final de la barra lateral (un ícono de puerta cuando la barra está contraída). Termina la sesión de la app. Donde está configurado el cierre del proveedor de acceso, también termina esa sesión y llegas a una página en inglés con el título `Signed out` y el enlace `Sign in again`. Si no, vuelves directo a `Iniciar sesión`.",
            },
            {
              kind: "errors",
              rows: [
                {
                  code: "INVALID_CREDENTIALS",
                  meaning: "Correo o contraseña incorrectos para esta organización.",
                  fix: "Reescribe la contraseña, o usa `Volver` si el correo está mal. Si la olvidaste, pide ayuda al administrador de tu organización; el campo de contraseña en `Consola de admin → Usuarios` no cambia la contraseña del proveedor de acceso.",
                },
                {
                  code: "No se completó el inicio de sesión",
                  meaning: "Google, GitHub o el paso de la organización no terminaron.",
                  fix: "Inténtalo de nuevo o inicia sesión con tu contraseña.",
                },
              ],
            },
          ],
        },
        {
          id: "account",
          title: "Mi cuenta",
          blocks: [
            {
              kind: "p",
              text: "Abre `Mi cuenta` desde la barra lateral para ver `Tu acceso` (correo de sesión, cada asignación de rol y cómo funcionan los roles), cambiar el nombre para mostrar en el área de trabajo y gestionar tu contraseña local cuando el inicio por correo esté habilitado. Cualquier persona con sesión iniciada puede hacerlo — no está limitado a los administradores de la organización.",
            },
            {
              kind: "p",
              text: "Si tu cuenta usa correo y contraseña (incluida la invitación Cognito con contraseña en hosts LAN), también puedes fijar una contraseña local nueva: escribe la actual y una nueva (al menos 8 caracteres). Las cuentas vinculadas con Google o GitHub muestran un aviso en su lugar — el cambio de contraseña queda en ese proveedor (`PASSWORD_CHANGE_NOT_ALLOWED`). Los administradores de la organización y gestores de inventario también ven `Gestionar asignación de roles` desde `Tu acceso`.",
            },
            {
              kind: "p",
              text: "Cuando tu rol incluye `Tokens de acceso a la API`, `Mi cuenta` también lista tus tokens personales. Crea uno con un nombre y una vigencia de 1 a 365 días (90 por defecto). Copia el secreto de inmediato; se muestra una sola vez y no se guarda. Un token puede hacer lo que tus roles permiten en cada solicitud, y deja de servir si esos roles cambian, si tu membresía se desactiva, o cuando vence o se revoca. Envíalo como `Authorization: Bearer vpt_…`.",
            },
          ],
        },
        {
          id: "layout",
          title: "La disposición de la bancada",
          blocks: [
            {
              kind: "list",
              items: [
                "**Barra lateral (izquierda):** marca, tu correo, el ícono de persona de `Mi cuenta` a su lado, los módulos que puedes abrir, el selector de idioma y `Cerrar sesión`. Solo aparecen los módulos que tus roles permiten.",
                "**Botón de contraer:** el botón de tres líneas arriba de la barra la reduce a una franja de íconos. Pasa el cursor sobre un ícono para ver su nombre. La elección se recuerda en este dispositivo.",
                "**Móvil:** en pantallas pequeñas la barra se oculta. Usa el botón redondo de menú abajo a la izquierda para abrirla; pulsa `Esc` o toca fuera para cerrarla.",
                "**Encabezado (arriba, oscuro):** tu `Ubicación de trabajo`, el botón `Cambiar` / `Listo` y la búsqueda global.",
                "**Área principal:** el módulo actual. El texto verde confirma una acción exitosa. Un panel rojo explica un problema: su título es un código estable (por ejemplo `INSUFFICIENT_STOCK`) y el texto indica qué hacer. Cada guía lista sus códigos.",
              ],
            },
          ],
        },
        {
          id: "working-location",
          title: "Elegir una ubicación de trabajo",
          blocks: [
            {
              kind: "p",
              text: "Muchas acciones ocurren en un lugar concreto: consumir de una tolva, recibir mercancía en un galpón o fijar una política de stock. La `Ubicación de trabajo` del encabezado indica dónde estás trabajando ahora.",
            },
            {
              kind: "steps",
              items: [
                "Haz clic en `Cambiar` en el encabezado.",
                "Elige un `Sitio` (granja) y luego un `Galpón` (edificio).",
                "Si tu organización usa la jerarquía corral/tolva, también puedes elegir `Corral` y `Tolva`. Si no, se usa automáticamente el almacenamiento por defecto del galpón.",
                "Haz clic en `Listo`. La ruta (por ejemplo `Granja Norte > Galpón 2`) muestra tu selección.",
              ],
            },
            {
              kind: "list",
              items: [
                "Un galpón marcado `(sin almacenamiento)` aún no tiene almacenamiento. Al elegirlo se crea el almacenamiento por defecto.",
                "Los sitios y galpones inactivos no se ofrecen.",
                "Si no hay ubicaciones, el encabezado muestra `Aún no hay ubicaciones.` con el enlace `Crear un sitio` (necesitas el rol de Ubicaciones).",
                "La selección se mantiene durante la sesión de esta pestaña del navegador.",
              ],
            },
            {
              kind: "note",
              tone: "note",
              text: "Módulos que usan la ubicación de trabajo: Panel (existencias de trabajo), Consumir (la tolva de la que descuentas), Compras (la granja de la orden y la tolva donde llega la mercancía), Reposición (la tolva de la política) y Transferencias (la tolva origen por defecto).",
            },
          ],
        },
        {
          id: "search",
          title: "Buscar todo",
          blocks: [
            {
              kind: "p",
              text: "La búsqueda del encabezado encuentra artículos, transacciones del libro, órdenes de compra, solicitudes de compra y solicitudes de reposición en todas las ubicaciones a las que tienes acceso. Pulsa `/` en cualquier lugar para enfocarla.",
            },
            {
              kind: "list",
              items: [
                "Texto libre: código de artículo, código de lote, correo, número de OC o proveedor.",
                "Acota por tipo con una palabra: `item`, `txn`, `po`, `request`, `replenishment`.",
                "Filtra por persona: `author:me`, `by:jordan@granja.com`, `owner:…`.", // papita: allow-secret (reviewed D7: search-syntax example in user help)
                "Filtra por tiempo: `created:>=2024-01-01`, `created_at<=2024-06-30`, `deleted:true`. Operadores: `>=`, `<=`, `>`, `<`, `=`.",
                "El selector de alcance cambia entre `Todas mis ubicaciones` y solo la ubicación de trabajo. Los resultados de tu ubicación de trabajo aparecen primero.",
                "Los resultados del libro ya revertidos se marcan `Ya corregido`.",
              ],
            },
          ],
        },
        {
          id: "language",
          title: "Cambiar el idioma",
          blocks: [
            {
              kind: "p",
              text: "Usa el selector de idioma al final de la barra lateral para cambiar entre inglés y español (Latinoamérica). La elección se guarda en este navegador y aplica de inmediato, también a este manual. Quien nunca eligió idioma ve el idioma predeterminado de la organización, que un administrador fija en `Consola de admin → Administración y preferencias`.",
            },
          ],
        },
        {
          id: "roles",
          title: "Roles: quién puede hacer qué",
          blocks: [
            {
              kind: "p",
              text: "El acceso viene de las asignaciones de rol. Cada asignación da un rol a un usuario en un sitio (granja). Un usuario puede tener varios roles en varios sitios. La bancada y el servidor siempre verifican tus asignaciones en vivo, así que un cambio aplica en la siguiente carga de página.",
            },
            {
              kind: "statuses",
              rows: [
                { status: "tenant_admin", text: "Administrador de la organización. Abre la Consola de admin, gestiona usuarios, roles, unidades de medida y configuración, y puede usar todos los módulos en toda la organización." },
                { status: "inventory_manager", text: "Gestor de inventario de un sitio: ubicaciones, catálogo, consumo, las tres pestañas de compras, ingreso de comprobante, transferencias, correcciones de libro, políticas y despacho de reposición, planta de alimento y asignación de roles en ese sitio." },
                { status: "approver", text: "Crea y aprueba o rechaza solicitudes de compra, y aprueba o rechaza solicitudes de reposición. No crea órdenes ni recibe mercancía." },
                { status: "veterinarian", text: "Usa Cumplimiento: grupos animales, emisión y revocación de VFD, evidencia y autorización de retiro." },
                { status: "procurement_requests", text: "Solo crea solicitudes de compra (Compras → Solicitudes)." },
                { status: "procurement_orders", text: "Solo crea, confirma y cancela órdenes de compra (Compras → Órdenes), incluida la conversión de solicitudes aprobadas." },
                { status: "procurement_receive", text: "Solo recibe líneas de OC confirmadas (Compras → Recibir en sitio)." },
              ],
            },
            { kind: "p", text: "Los administradores también pueden crear roles personalizados con cualquiera de los permisos siguientes. Consulta la guía de la Consola de admin." },
          ],
        },
        {
          id: "permissions",
          title: "Permisos y los módulos que habilitan",
          blocks: [
            {
              kind: "statuses",
              rows: [
                { status: "locations.manage", text: "Ubicaciones." },
                { status: "catalog.manage", text: "Catálogo." },
                { status: "stock.consume", text: "Consumir (y leer VFD para elegir uno)." },
                { status: "procurement.requests", text: "Compras → Solicitudes (crear)." },
                { status: "procurement.approve", text: "Compras → Solicitudes (aprobar o rechazar)." },
                { status: "procurement.orders", text: "Compras → Órdenes y conversión de solicitudes aprobadas." },
                { status: "procurement.receive", text: "Compras → Recibir en sitio." },
                { status: "receipts.intake", text: "Ingreso de comprobante." },
                { status: "transfers.manage", text: "Transferencias." },
                { status: "ledger.correct", text: "Correcciones de libro: revertir movimientos, corregir metadatos de OC/traslados y ver auditoría." },
                { status: "counts.manage", text: "Conteos de inventario (en el servidor; aún sin pantalla en la bancada)." },
                { status: "replenishment.manage", text: "Reposición: políticas, evaluación, despacho." },
                { status: "replenishment.approve", text: "Reposición: aprobar o rechazar solicitudes." },
                { status: "compliance.manage", text: "Cumplimiento." },
                { status: "feed_mill.manage", text: "Planta de alimento." },
                { status: "grants.assign", text: "Pantalla de asignación de roles (en tu sitio)." },
              ],
            },
            {
              kind: "note",
              tone: "note",
              text: "Algunos módulos pueden apagarse para toda la organización (Transferencias, Correcciones de libro, Reposición, Cumplimiento, Planta de alimento). Un módulo apagado desaparece de la barra lateral y de este manual, incluso para administradores.",
            },
          ],
        },
        {
          id: "conventions",
          title: "Convenciones de todas las pantallas",
          blocks: [
            {
              kind: "list",
              items: [
                "Cada campo tiene una línea de ayuda bajo su etiqueta. Los campos obligatorios deben llenarse antes de que el botón funcione.",
                "Los campos de fecha y hora opcionales, como `Occurred at (optional)`, usan la hora actual del servidor (UTC) si quedan vacíos. Llénalos solo para registrar un evento pasado.",
                "Los campos `Código` opcionales generan un código hexadecimal de 8 caracteres si quedan vacíos.",
                "Los identificadores largos (UUID) se muestran recortados a 8 caracteres en las listas. Los ids completos aparecen donde necesitas copiarlos, como los `txn` tras un consumo.",
                "El libro nunca se edita ni se borra. Si registras algo mal, registra una corrección en `Correcciones de libro` y vuelve a registrarlo bien.",
                "Cada guardado está protegido contra doble envío. Si ves `IDEMPOTENCY_KEY_CONFLICT`, el formulario se reenvió con datos distintos; simplemente envía de nuevo.",
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Preguntas frecuentes",
          blocks: [
            { kind: "subheading", text: "Un módulo que necesito no aparece en la barra lateral." },
            { kind: "p", text: "O no tienes un rol que lo incluya en ningún sitio, o el módulo está apagado para tu organización. Pide ayuda a un administrador y recarga la página después de la asignación." },
            { kind: "subheading", text: "Veo `FORBIDDEN` aunque el módulo es visible." },
            { kind: "p", text: "Los roles son por sitio. Puedes tener el rol en otra granja pero no en el sitio de tu ubicación de trabajo. Cambia la ubicación o pide una asignación en este sitio." },
            { kind: "subheading", text: "¿Dónde se guarda el saldo de stock?" },
            { kind: "p", text: "En ningún lado como número escrito — siempre es la suma de los movimientos del libro. Por eso las correcciones son movimientos nuevos y no ediciones." },
          ],
        },
      ],
      related: ["dashboard", "locations", "catalog", "procurement", "admin"],
      terms: ["tenant", "tenant-slug", "access-request", "working-location", "role-grant", "permission", "ledger", "global-search", "module-flag", "idempotency-key", "uuid"],
    },

    insights: {
      title: "Análisis",
      summary:
        "Vista de dirección de lo que la operación compra, guarda, usa, desperdicia y deja vencer, en cantidad y dinero, por cualquier rebanada de la organización: sitio, galpón, etapa productiva, categoría, producto o proveedor. Esta guía explica cómo leer cada tarjeta KPI, gráfico y tabla en las pestañas de Análisis del Panel.",
      audience:
        "Dirección y gestores con el permiso `insights.view`. Las columnas de dinero también necesitan `insights.cost.view`.",
      sections: [
        {
          id: "overview",
          title: "Para qué sirve Análisis",
          blocks: [
            {
              kind: "p",
              text: "Análisis te ayuda a ver dónde las decisiones de compra y de existencias cuestan dinero. Cada cifra se calcula al abrir la página desde el libro, las órdenes de compra, las recepciones y los lotes. En el Panel, Análisis aparece como pestañas bajo el título del Panel: `Resumen`, `Compras`, `Mes a mes`, `Existencias`, `Desperdicio`, `Vencimientos` (con Cumplimiento), `Balance` y `Análisis profundo` (cuando el costo está permitido).",
            },
            {
              kind: "list",
              items: [
                "**¿A dónde va el dinero?** Gasto comprometido en órdenes, gasto recibido y el costo de lo que cada sitio, galpón o etapa consumió.",
                "**¿Dónde hay sobrecompra?** Productos cuya cobertura supera el límite de tu organización.",
                "**¿Dónde falta?** Productos por agotarse, o ya sin existencias con uso reciente.",
                "**¿Qué se pierde?** Desperdicio y existencias por vencer.",
                "**¿Compramos bien?** Precio pagado frente al acordado, tendencias mes a mes y compras que subieron de un periodo al siguiente.",
              ],
            },
          ],
        },
        {
          id: "before",
          title: "Antes de empezar",
          blocks: [
            {
              kind: "list",
              items: [
                "Necesitas el permiso `insights.view`, con el rol `director` o un rol personalizado. Los administradores de la organización siempre lo tienen.",
                "El dinero (gasto, costo, valor) también necesita `insights.cost.view`. Sin él ves las mismas páginas solo en cantidades. `Análisis profundo` también necesita ver costo.",
                "Tu administrador decide qué parte de la organización ves (ver `Tu alcance`). Una página vacía dice `Nada en este recorte.` La línea `Alcance` nombra toda la organización, un alcance de Análisis limitado o los sitios de tus permisos de rol.",
                "Los costos vienen de las recepciones. Un producto recibido por Compras tiene costo.",
                "Los administradores eligen qué pestañas aparecen. Una pestaña faltante suele estar apagada en Administración → Análisis, no es un error.",
              ],
            },
            {
              kind: "note",
              tone: "tip",
              text: "Abre Análisis desde las pestañas del Panel (`/`), o llega a `/insights` tras iniciar sesión si tu organización fijó esa página de inicio para tu rol.",
            },
          ],
        },
        {
          id: "access",
          title: "Tu alcance",
          blocks: [
            {
              kind: "p",
              text: "El alcance es la parte de la organización que puedes ver. Los filtros de la página solo pueden estrecharlo, nunca ampliarlo.",
            },
            {
              kind: "list",
              items: [
                "**Toda la organización:** la fija un administrador para directores que cubren todas las granjas.",
                "**Desde tus roles de sitio** (predeterminado): los sitios donde tienes un rol con acceso a Análisis.",
                "**Restringido:** reglas más estrechas encima, por sitio, galpón, etapa, categoría, producto o proveedor.",
              ],
            },
            {
              kind: "note",
              tone: "note",
              text: "El alcance se revisa en el servidor cada vez que cargas la página. Un cambio aplica en la siguiente carga. Cuando el dinero está oculto para tu rol, la página igual carga y aparece la nota `El dinero está oculto para tu rol.`.",
            },
          ],
        },
        {
          id: "filters",
          title: "Chrome, filtros y tiempo",
          blocks: [
            {
              kind: "subheading",
              text: "Acciones de la página",
            },
            {
              kind: "list",
              items: [
                "`Guardar esta página en PDF` imprime la pestaña actual tal como se ve y luego las demás pestañas activas, para guardar un archivo desde el diálogo de impresión del navegador.",
                "`Exportar CSV` requiere `insights.export` y descarga las filas y columnas de dinero que puedes ver en esta pestaña. La descarga queda registrada.",
                "`Configurar Análisis` abre la configuración de administración cuando tu rol puede configurar o asignar alcance.",
              ],
            },
            {
              kind: "subheading",
              text: "Campos de filtro",
            },
            {
              kind: "fields",
              rows: [
                { name: "Mostrar filtros / Ocultar filtros", required: false, text: "Abre o cierra el panel de filtros compartido. La línea de resumen bajo las pestañas siempre nombra lo activo." },
                { name: "Sitio", required: false, text: "Un sitio, o todos los sitios de tu alcance." },
                { name: "Galpón", required: false, text: "Un galpón. Algunas cifras de compra existen solo por sitio." },
                { name: "Etapa", required: false, text: "Etapa productiva tomada de la ubicación." },
                { name: "Categoría", required: false, text: "Clase de producto, por ejemplo productos médicos o insumos." },
                { name: "Producto", required: false, text: "Un artículo del catálogo." },
                { name: "Proveedor", required: false, text: "Un proveedor." },
                { name: "Agrupar por", required: false, text: "La dimensión de las filas en Compras, Existencias y Desperdicio. Resumen y Mes a mes no agrupan." },
                { name: "Corte de mes", required: false, text: "Un mes calendario. Los encabezados marcan `abierto` (sigue hasta hoy), `cerrado` (terminó) o `parcial` (rango personalizado que no llena un mes)." },
                { name: "Desde / Hasta", required: false, text: "Rango de fechas personalizado en lugar de un corte de mes." },
                { name: "Agrupación", required: false, text: "Día, semana, mes, trimestre o año para chispas y series cuando la API agrupa el historial." },
                { name: "Moneda", required: false, text: "Deja las cifras de dinero en una sola moneda. Los montos en monedas distintas nunca se suman." },
                { name: "Limpiar", required: false, text: "Quita los parámetros de filtro y vuelve al horizonte predeterminado." },
              ],
            },
            {
              kind: "list",
              items: [
                "Cada filtro forma parte de la dirección de la página. Márcala, compártela o usa Atrás para volver a la misma vista.",
                "Cuando el uso no se registra en la organización, un aviso dice que lo consumido refleja lo recibido.",
                "Existencias también ofrece un bloque `Escenario` para límites de cobertura solo en esta vista (ver Existencias).",
              ],
            },
          ],
        },
        {
          id: "reading-kpis",
          title: "Cómo leer las tarjetas KPI",
          blocks: [
            {
              kind: "p",
              text: "La mayoría de las pestañas de Análisis abren con una franja `Cifras clave` (y Resumen también tiene `Presión de existencias`). Cada tarjeta se escanea de arriba abajo antes de abrir una tabla.",
            },
            {
              kind: "fields",
              rows: [
                { name: "Título de sección + ?", required: true, text: "Nombra la franja. Pasa el mouse o el foco por `?` para una definición corta de lo que mide bajo los filtros actuales." },
                { name: "Etiqueta", required: true, text: "El nombre de la medida (`Recibido`, `Tasa de desperdicio`, `Sin existencias`, …)." },
                { name: "Chispa", required: false, text: "Mini tendencia de lo más antiguo a lo más reciente cuando la API devuelve al menos dos cubos. Es decorativa; el número grande y el delta llevan los valores." },
                { name: "Valor", required: true, text: "Cifra principal: dinero, porcentaje, ratio, conteo de lugares, o un guión cuando está vacío." },
                { name: "Delta", required: false, text: "Cambio frente al tramo anterior de igual duración (`↑` / `↓` / `→` porcentaje, o dinero vs el anterior). El color sigue la dirección; la flecha nunca es la única pista." },
                { name: "Detalle", required: false, text: "Línea secundaria: conteos de movimientos o lugares, `Sobre la meta`, monedas extra (`También …`) o notas." },
                { name: "Tono", required: false, text: "El borde de la tarjeta usa neutro, ok, aviso, riesgo o exceso para distinguir presión y flujo sano de un vistazo." },
              ],
            },
            {
              kind: "note",
              tone: "tip",
              text: "Las tarjetas se actualizan al cambiar los filtros. Qué tarjetas de Resumen aparecen sigue la configuración de visualización en Administración → Análisis (`received_spend`, `consumed_cost`, `excess_value`, `waste`, variantes de cantidad y códigos relacionados).",
            },
          ],
        },
        {
          id: "overview-page",
          title: "Pestaña Resumen",
          blocks: [
            {
              kind: "p",
              text: "`Resumen` es el tablero del periodo filtrado. Lee primero las fichas de atención, luego las franjas KPI, luego las tablas de cobertura y de compras debajo.",
            },
            {
              kind: "subheading",
              text: "Requiere atención",
            },
            {
              kind: "list",
              items: [
                "Aparece cuando hay lugares sin existencias, en riesgo o con movimientos de desperdicio en el rango.",
                "Las fichas muestran `Sin existencias`, `En riesgo` y `Desperdicio` con conteos o dinero.",
                "`Abrir en Balance` y `Abrir en Vencimientos` saltan a las pestañas detalladas sin borrar los filtros que aún aplican.",
              ],
            },
            {
              kind: "subheading",
              text: "Presión de existencias",
            },
            {
              kind: "fields",
              rows: [
                { name: "Sin existencias", required: false, text: "Lugares en cero con el producto aún en uso." },
                { name: "En riesgo", required: false, text: "Lugares cuya cobertura en días está bajo el mínimo de riesgo." },
                { name: "Exceso", required: false, text: "Lugares sobre el límite de exceso; puede mostrar dinero inmovilizado más el conteo de lugares." },
              ],
            },
            {
              kind: "subheading",
              text: "Cifras clave",
            },
            {
              kind: "fields",
              rows: [
                { name: "Recibido", required: false, text: "Lo pagado en recepciones del rango, con conteo de movimientos, delta vs el periodo anterior y chispa cuando hay serie." },
                { name: "Consumido", required: false, text: "Lo usado, valorado al costo del lote. Se oculta cuando el consumo refleja recepciones; entonces un aviso lo explica." },
                { name: "Desperdicio", required: false, text: "Costo de bajas en el rango y conteo de movimientos." },
                { name: "Rotación", required: false, text: "Costo consumido ÷ valor promedio del inventario al cierre de cada mes del rango. Un año completo suele compararse con 6–12; esa banda es comparación, no otra fórmula." },
                { name: "Moneda de reporte", required: false, text: "Totales convertidos de Recibido / Consumido / Desperdicio cuando un administrador fijó moneda de reporte. Lista las monedas sin tasa en lugar de inventar una conversión." },
              ],
            },
            {
              kind: "subheading",
              text: "Tablas de cobertura",
            },
            {
              kind: "list",
              items: [
                "Las tablas `Exceso` y `En riesgo` listan producto, sitio, días de cobertura, estado y `Abrir órdenes` cuando Compras está en tu rol.",
                "Las insignias de estado coinciden con Existencias: Saludable, Exceso, En riesgo, Sin existencias.",
              ],
            },
            {
              kind: "subheading",
              text: "Tablas de compra en Resumen",
            },
            {
              kind: "list",
              items: [
                "`Compras que subieron` lista productos cuya cantidad pedida aumentó de un periodo al siguiente (ver esa sección).",
                "`Compras y lo que se usó` muestra líneas de orden y cómo se usaron esos lotes (la misma tabla que Compras).",
              ],
            },
          ],
        },
        {
          id: "purchasing",
          title: "Pestaña Compras",
          blocks: [
            {
              kind: "subheading",
              text: "Franja KPI",
            },
            {
              kind: "fields",
              rows: [
                { name: "Comprometido", required: true, text: "Cantidad × precio acordado en líneas de órdenes confirmadas. Órdenes y líneas canceladas quedan fuera. El detalle es el conteo de movimientos; chispa y delta comparan con el tramo anterior igual." },
                { name: "Recibido", required: true, text: "Cantidad × el precio realmente pagado en recepciones del rango." },
              ],
            },
            {
              kind: "subheading",
              text: "Compras y lo que se usó",
            },
            {
              kind: "p",
              text: "Cada fila es una línea de orden. Lo usado, lo desperdiciado y lo que queda son los lotes que creó esa línea. Usa preferencias y filtros de columna para reordenar, ocultar o buscar.",
            },
            {
              kind: "fields",
              rows: [
                { name: "Orden de compra", required: true, text: "Número de OC y línea." },
                { name: "Producto / Proveedor / Sitio", required: true, text: "Identidad de catálogo y lugar de la línea." },
                { name: "Pedido / Recibido", required: true, text: "Cantidades de la línea y lo que realmente llegó." },
                { name: "Consumido", required: false, text: "Se muestra cuando el uso se registra; si no, la tabla sigue el proxy de recepción." },
                { name: "¿Usado?", required: false, text: "`Consumido`, `Parcial`, `No consumido` o `No recibido`." },
                { name: "Desperdicio / Todavía en mano", required: false, text: "Dado de baja vs restante de los lotes de esta línea." },
                { name: "Movimientos", required: false, text: "Conteo de movimientos del libro ligados a esos lotes." },
                { name: "Oportunidad", required: false, text: "Siguiente paso sugerido: compras que subieron, pagó más de lo pedido, compra menos, renegocia, usa antes de vencer, reduce desperdicio, o Saludable." },
                { name: "Etiquetas", required: false, text: "Etiquetas del catálogo cuando la columna está activa." },
              ],
            },
            {
              kind: "note",
              tone: "warn",
              text: "Las filas se resaltan cuando la línea está sobrecomprada o se pagó por encima del precio acordado más allá de la tolerancia.",
            },
            {
              kind: "subheading",
              text: "Pagado frente a pedido",
            },
            {
              kind: "list",
              items: [
                "Una fila por grupo (de `Agrupar por`) y moneda.",
                "El dinero es (precio pagado − precio acordado) × cantidad recibida cuando la recepción está en la misma moneda que la línea.",
                "`Sobre el precio acordado` aparece cuando la variación supera tu tolerancia de precio (2% por defecto).",
              ],
            },
            {
              kind: "note",
              tone: "tip",
              text: "Usa `Agrupar por` Proveedor con un producto para comparar proveedores. La tolerancia de tiempo de entrega y la gracia de cumplimiento son umbrales de la organización en Administración → Análisis, no gráficos de esta página.",
            },
          ],
        },
        {
          id: "monthly",
          title: "Pestaña Mes a mes",
          blocks: [
            {
              kind: "p",
              text: "`Compras mes a mes, por producto` muestra cada producto registrado como fila y cada mes del rango como columna. Las líneas de órdenes confirmadas se agrupan por la fecha de compra de la orden (fecha de factura; día de confirmación si no hay factura).",
            },
            {
              kind: "fields",
              rows: [
                { name: "Mostrar", required: true, text: "`Todo`, `Dinero`, `Cantidad` o `Compras` (conteo de líneas). Dinero y conteos de compra combinan unidades; la cantidad lista cada unidad cuando un producto se compró en más de una." },
                { name: "Buscar un producto", required: false, text: "Filtra filas por código, nombre o etiqueta." },
                { name: "Ocultar productos sin compras", required: false, text: "Oculta filas que son solo guiones en los meses visibles." },
                { name: "Descargar", required: false, text: "CSV o Excel de la tabla filtrada." },
              ],
            },
            {
              kind: "list",
              items: [
                "Los encabezados de mes marcan `abierto` o `cerrado`. Un mes abierto corre hasta hoy y aún puede cambiar.",
                "Cada celda de mes muestra su cambio frente al mes anterior (`nuevo`, o ▲/▼ porcentaje) para dinero y conteos de compra.",
                "Un guión significa que ese producto no se compró en ese mes. La columna Total suma las métricas visibles entre meses.",
                "El pie cuenta cuántos de los productos registrados se muestran tras búsqueda y filtros de vacíos.",
              ],
            },
          ],
        },
        {
          id: "bought-ahead",
          title: "Compras que subieron",
          blocks: [
            {
              kind: "p",
              text: "Un producto se lista cuando la cantidad pedida subió de un mes al siguiente. En Balance con ventana semanal, Semanas compara una semana con la siguiente. El bloque aparece en Resumen y se enlaza desde Balance al recorrer o fijar un periodo del gráfico.",
            },
            {
              kind: "fields",
              rows: [
                { name: "Anterior / Posterior", required: true, text: "Cantidad pedida en el periodo anterior y en el posterior." },
                { name: "Aumento", required: true, text: "Insignia de cantidad con signo: positiva (subió), cero o negativa. El tono coincide con las fichas de banda de Balance (sobre / dentro / bajo)." },
                { name: "Dinero", required: false, text: "Gasto comprometido del periodo posterior cuando el costo es visible." },
                { name: "Producto / Sitio / UdM", required: true, text: "Dónde ocurrió el aumento." },
              ],
            },
            {
              kind: "list",
              items: [
                "Al enlazarse desde Balance, la tabla filtra subidas alrededor del periodo del gráfico bajo el cursor (o el foco fijado). Las filas del producto graficado van primero; otros sitios y productos que subieron en el mismo periodo quedan para comparar.",
                "Un estado de foco vacío significa que ninguna compra subió hacia o desde ese periodo en la ventana.",
              ],
            },
          ],
        },
        {
          id: "stock",
          title: "Existencias y cobertura",
          blocks: [
            {
              kind: "subheading",
              text: "Franja KPI",
            },
            {
              kind: "fields",
              rows: [
                { name: "Existencia", required: true, text: "Valor de inventario en el alcance (cuando el costo es visible) más el conteo de lugares." },
                { name: "Exceso / En riesgo / Sin existencias", required: false, text: "Conteos de lugares por estado; las tarjetas aparecen solo cuando ese estado tiene al menos una fila." },
              ],
            },
            {
              kind: "subheading",
              text: "Tabla de días de cobertura",
            },
            {
              kind: "fields",
              rows: [
                { name: "Producto / Sitio", required: true, text: "Identidad del lugar. Agrupar por sitio, galpón, etapa o producto cambia el grano de las filas." },
                { name: "Existencia", required: true, text: "Cantidad y UdM desde el libro." },
                { name: "Días de cobertura", required: true, text: "Existencia ÷ uso diario promedio según la base de la organización (o del escenario)." },
                { name: "Estado", required: true, text: "`Saludable`, `Exceso`, `En riesgo` o `Sin existencias`." },
              ],
            },
            {
              kind: "list",
              items: [
                "En riesgo significa menos días de cobertura que el mínimo (14 por defecto). Exceso significa más que el máximo (90 por defecto).",
                "Sin existencias significa que no queda nada mientras el producto sigue en uso.",
                "`Escenario` te deja probar otros días en riesgo, de exceso y base de uso diario en esta página. No se guarda para otros hasta que elijas `Guardar como predeterminado` (permiso de configurar).",
                "Las listas largas muestran la primera página de filas con el conteo del resto; la impresión a PDF expande todas las filas.",
              ],
            },
            {
              kind: "note",
              tone: "note",
              text: "Un producto sin uso reciente no se llama exceso. No hay demanda con qué medirlo.",
            },
          ],
        },
        {
          id: "waste",
          title: "Desperdicios y ajustes",
          blocks: [
            {
              kind: "subheading",
              text: "Franja KPI",
            },
            {
              kind: "fields",
              rows: [
                { name: "Desperdicio", required: true, text: "Costo de baja (cantidad × costo del lote) separado por moneda, más conteo de movimientos y delta vs el periodo anterior." },
                { name: "Tasa de desperdicio · {moneda}", required: false, text: "Costo de desperdicio ÷ (costo consumido + costo de desperdicio). El detalle muestra `Sobre la meta` cuando la tasa supera la meta de la organización (3% por defecto)." },
              ],
            },
            {
              kind: "subheading",
              text: "Tabla de motivos",
            },
            {
              kind: "fields",
              rows: [
                { name: "Agrupar por", required: true, text: "Sitio, galpón, etapa, artículo o proveedor según el filtro." },
                { name: "Conteo", required: true, text: "Movimientos de desperdicio en el grupo." },
                { name: "Motivos", required: true, text: "Códigos registrados en los movimientos: Ruptura de cadena de frío, Contaminado, Dañado, Vencido, Derrame." },
              ],
            },
          ],
        },
        {
          id: "expiry",
          title: "Exposición a vencimientos",
          access: MODULE_ACCESS.insightsExpiry,
          blocks: [
            {
              kind: "p",
              text: "Con Cumplimiento activo, `Vencimientos` muestra el valor del stock que vence dentro de tus ventanas y el valor ya vencido. Las ventanas se definen en Administración → `Exposición a vencimientos`. La revisión diaria usa el mismo horizonte.",
            },
            {
              kind: "subheading",
              text: "Franja KPI",
            },
            {
              kind: "fields",
              rows: [
                { name: "Por vencer", required: false, text: "Conteo de lotes (y dinero cuando es visible) dentro de las ventanas configuradas." },
                { name: "Lotes vencidos", required: false, text: "Lotes ya pasados de vencimiento, con dinero cuando es visible." },
              ],
            },
            {
              kind: "subheading",
              text: "Gráfico de exposición a vencimientos",
            },
            {
              kind: "list",
              items: [
                "Barras horizontales por cada ventana `En {days} días o menos`, luego `Lotes vencidos`, luego `Lotes sin fecha de vencimiento`.",
                "El dinero es la existencia por lo pagado por ese lote, separado por moneda.",
                "Los lotes de alimento con fecha quedan fuera de las ventanas hasta que un administrador active `expiry_include_feed`. Los lotes sin fecha nunca se ocultan.",
              ],
            },
            {
              kind: "subheading",
              text: "Lotes más próximos a vencer",
            },
            {
              kind: "fields",
              rows: [
                { name: "Lote / Producto / Sitio", required: true, text: "Identidad del lote y dónde está." },
                { name: "Días restantes", required: true, text: "Días calendario hasta el vencimiento (negativo si ya venció)." },
                { name: "Estado", required: true, text: "`Saludable`, `Por vencer` o `Vencido`." },
              ],
            },
            {
              kind: "list",
              items: [
                "Las filas por vencer ofrecen `Abrir transferencias` y `Registrar consumo` cuando esos módulos están en tu rol.",
                "La lista de triage del Panel muestra los lotes de la primera ventana, con `Ver los {n} lotes de esta ventana` enlazando aquí.",
              ],
            },
          ],
        },
        {
          id: "balance",
          title: "Pestaña Balance",
          blocks: [
            {
              kind: "p",
              text: "Balance compara cantidades pedidas, recibidas y consumidas por producto y sitio contra una banda de promedio móvil. Recibido incluye recepciones de proveedor más transferencias entrantes. Las alertas sobre la banda aparecen mientras el periodo sigue abierto; las bajo la banda, para el último periodo cerrado.",
            },
            {
              kind: "subheading",
              text: "Fichas de alerta y resumen de ventana",
            },
            {
              kind: "list",
              items: [
                "Las fichas cuentan filas sobre la banda y bajo la banda en los datos cargados.",
                "El resumen se lee como `promedio móvil mensual de 3 periodos · banda ±25%` — esa es la ventana de balance que alimenta alertas y la banda sombreada de los gráficos.",
                "`Guardar mi panel` guarda tus filtros de Balance y la ventana del gráfico para este usuario del navegador.",
              ],
            },
            {
              kind: "subheading",
              text: "Filtros de Balance",
            },
            {
              kind: "fields",
              rows: [
                { name: "Periodo", required: true, text: "`Actual (en curso)` o `Último completo`." },
                { name: "Sitio / Producto / Etiquetas", required: false, text: "Estrecha qué filas se cargan." },
                { name: "Mostrar", required: false, text: "Qué métricas aparecen en la tabla: todas, solo órdenes, recibido, consumido, o solo ratio consumo/compra." },
                { name: "Solo alertas", required: false, text: "Oculta filas que están dentro de la banda." },
              ],
            },
            {
              kind: "subheading",
              text: "Ventana de tiempo del gráfico",
            },
            {
              kind: "list",
              items: [
                "`Alerta` usa la ventana móvil guardada en la banda (granularidad × historial).",
                "`Días` / `Semanas` / `Meses` van desde la compra más antigua hasta hoy, o los últimos 1–12 meses.",
                "`Fechas personalizadas` usa Desde/Hasta. `Agrupar columnas por` define cubos de día, semana o mes.",
                "`Todo en vista` restablece el zoom de Balance para que ambos gráficos muestren todos los periodos de la ventana.",
              ],
            },
            {
              kind: "subheading",
              text: "Gráfico de historial de Balance",
            },
            {
              kind: "list",
              items: [
                "Órdenes y recepciones se dibujan hacia arriba; el consumo hacia abajo. Cada lado del eje se ajusta a valores típicos para que una recepción enorme no aplaste la banda de uso; las puntas marcan valores atípicos.",
                "`Escala Y`: `Totales` (UdM absolutas), `% base` (0% = consumo del promedio móvil; banda normal de uso aprox. −75% a −125%), `Δ PoP` / `% PoP` (cambio periodo a periodo) o `Log`.",
                "Recorre o usa flechas entre periodos; un clic fija el foco. Amplía periodos con zoom; arrastra el asa de altura para redimensionar.",
                "Las alertas del gráfico señalan picos de consumo, subconsumo, reposición bajo lo esperado y ciclos de reorden atrasados.",
              ],
            },
            {
              kind: "subheading",
              text: "Gráfico de Compras",
            },
            {
              kind: "list",
              items: [
                "Cada periodo de la ventana es una columna (cero cuando no hubo pedido), con la fecha de factura (o de confirmación).",
                "Alterna `Cant.` vs `Monto`. La línea sólida es la tendencia; la banda sombreada coincide con la ventana de promedio móvil de alertas.",
                "Las barras se leen como bajo / en / sobre la tendencia respecto a esa banda.",
              ],
            },
            {
              kind: "subheading",
              text: "Tabla por producto y sitio",
            },
            {
              kind: "fields",
              rows: [
                { name: "Producto / Sitio", required: true, text: "Identidad de la fila. Columna de etiquetas opcional." },
                { name: "Inicio / fin de periodo", required: true, text: "El periodo de alerta de la fila (o el periodo enfocado del gráfico al recorrer)." },
                { name: "Fechas de compra", required: false, text: "Fechas de factura o confirmación que aportan a las órdenes del periodo." },
                { name: "Órdenes / Recibido / Consumido / Consumo / compra", required: false, text: "Columnas de métrica con fichas de estado de banda y rango esperado inferior–superior." },
              ],
            },
            {
              kind: "list",
              items: [
                "Al recorrer o fijar el gráfico, la fila del producto enfocado muestra las cifras de ese periodo; las demás filas quedan visibles pero más tenues.",
                "Recibido puede dividirse en Proveedores vs Transferencias entrantes.",
                "Una fila sin suficientes periodos cerrados es `Sin historial suficiente`. Las alertas empiezan después del historial (3 periodos por defecto). El ancho de banda viene de la organización salvo un ajuste por sitio, categoría o producto — la fila muestra la procedencia.",
              ],
            },
          ],
        },
        {
          id: "deep-analysis",
          title: "Análisis profundo",
          blocks: [
            {
              kind: "p",
              text: "`Análisis profundo` ejecuta un análisis fijo y objetivo sobre los datos que alimentan los reportes activos de Análisis de tu organización — no solo sobre el gráfico o la vista guardada actual. Necesita `insights.cost.view` y la pestaña activa. Los hallazgos citan la regla y los números detrás.",
            },
            {
              kind: "subheading",
              text: "Configurar y ejecutar",
            },
            {
              kind: "fields",
              rows: [
                { name: "Reportes activos incluidos", required: true, text: "Solo se usan los reportes habilitados en la configuración de Análisis. Resumen permanece; los demás siguen los interruptores del administrador (Vencimientos necesita Cumplimiento)." },
                { name: "Lugar y horizonte", required: false, text: "Sitio, galpón, etapa, corte de mes o Desde/Hasta, y campos opcionales de escenario de Existencias." },
                { name: "Ventana y banda de balance", required: false, text: "Cuando Balance está activo, estos fijan la ventana de análisis si Desde/Hasta están vacíos." },
                { name: "Omitir caché y recalcular", required: false, text: "Fuerza una corrida nueva en lugar de una instantánea en caché." },
              ],
            },
            {
              kind: "subheading",
              text: "Cómo leer el resultado",
            },
            {
              kind: "fields",
              rows: [
                { name: "Insignia de consenso", required: true, text: "`Crítico confirmado`, `Advertencia confirmada`, `Divergente — vigilar` o `Saludable`." },
                { name: "Cuello de botella principal", required: true, text: "La clase de problema principal (sin existencias, exceso, tasa de desperdicio, compra adelantada, variación de precio, por vencer, o ninguno)." },
                { name: "Acción recomendada", required: true, text: "Disposición como acelerar una OC, transferir desde exceso, renegociar, priorizar FEFO, retener y verificar, o sin intervención." },
                { name: "Riesgo del ensamble", required: true, text: "Puntuación de riesgo combinada con barra de señal de escalamiento." },
                { name: "Alertas inferidas", required: false, text: "Título, severidad (Crítico / Advertencia / Info), explicación, acción y dinero de exposición." },
                { name: "Hallazgos clave", required: false, text: "Titular, sentimiento (Positivo / Negativo / Sin señal), narrativa e impacto en dinero." },
                { name: "Señales por aspecto", required: false, text: "Salud general más desempeño financiero, demanda y consumo, operaciones y suministro, y horizonte cercano, con barras de probabilidad." },
                { name: "Sitios en apuros marcados por Kev", required: false, text: "Salud por sitio cuando el análisis desglosa sitios." },
              ],
            },
            {
              kind: "note",
              tone: "note",
              text: "Si la corrida falla, las tablas centrales de Análisis siguen disponibles. Una insignia de caché significa que miras una instantánea exitosa anterior.",
            },
          ],
        },
        {
          id: "statuses",
          title: "Estados y alertas",
          blocks: [
            {
              kind: "statuses",
              rows: [
                { status: "Sobre la banda", text: "La cantidad del periodo está por encima del borde superior de la banda de promedio móvil." },
                { status: "Bajo la banda", text: "La cantidad está bajo la banda en un periodo cerrado." },
                { status: "Dentro de la banda", text: "Normal para esa métrica." },
                { status: "Sin historial suficiente", text: "Demasiados pocos periodos completos para calcular un promedio." },
                { status: "Saludable / Exceso / En riesgo / Sin existencias", text: "Estados de cobertura en Existencias y tablas de cobertura de Resumen." },
                { status: "Saludable / Por vencer / Vencido", text: "Estados de lote en Vencimientos." },
                { status: "Sobre el precio acordado", text: "Variación pagado-frente-a-pedido más allá de la tolerancia." },
                { status: "Sobre la meta", text: "Tasa de desperdicio sobre la meta de la organización." },
              ],
            },
            {
              kind: "list",
              items: [
                "Mientras un periodo está abierto, solo se levantan alertas sobre la banda. Las alertas bajo la banda aparecen cuando el periodo cierra.",
                "Códigos de tarjeta de visualización de Análisis: `received_spend`, `consumed_cost`, `excess_value`, `waste`, `expiring`, `received_qty`, `consumed_qty`, `excess_cover`, `waste_qty`, `expiring_lots`.",
                "Códigos de tarjeta del triage del Panel: `alerts_above`, `alerts_below`, `stock_outs`, `replenishment_or_baseline`, `insufficient_history`.",
              ],
            },
          ],
        },
        {
          id: "actions",
          title: "Actuar sobre una alerta",
          blocks: [
            {
              kind: "steps",
              items: [
                "Abre la alerta. El texto nombra la banda o el límite de cobertura y el siguiente paso.",
                "Sigue el enlace. Abre Compras, Transferencias, Consumo, el libro, Balance o el producto con el producto y el sitio ya elegidos.",
                "Si el módulo está apagado o no está en tu rol, el enlace lo explica y se detiene.",
              ],
            },
          ],
        },
        {
          id: "saved-views",
          title: "Vistas guardadas y exportación",
          blocks: [
            {
              kind: "p",
              text: "`Guardar esta vista` guarda los filtros actuales para ti. Compártela solo si puedes configurar Análisis; entonces las demás personas de la organización la ven. `Eliminar vista` quita una vista tuya. Las vistas compartidas son de solo lectura para los demás. `Exportar CSV` requiere `insights.export` y descarga las mismas filas y columnas de dinero que puedes ver. La descarga queda registrada.",
            },
          ],
        },
        {
          id: "settings",
          title: "Quién configura qué",
          blocks: [
            {
              kind: "list",
              items: [
                "Los administradores de la organización definen valores, ajustes, alcance, tarjetas, páginas de inicio, visibilidad de pestañas, la moneda de reporte y los archivos de configuración en Administración → Análisis.",
                "Los demás ven las cifras que producen esos valores. Un escenario en Existencias cambia solo tu pantalla hasta que lo guardes como predeterminado.",
                "Los valores de la ventana de balance viven en Administración → Ventana de balance; cada persona aún puede guardar un diseño personal del panel en la pestaña Balance.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Mensajes y cómo resolverlos",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "INSIGHTS_SCOPE_FORBIDDEN", meaning: "Ese sitio o filtro está fuera de tu alcance.", fix: "Quita el filtro, o pide a un administrador que amplíe tu alcance." },
                { code: "INSIGHTS_COST_FORBIDDEN", meaning: "La página solo trata de dinero y tu rol no puede ver el costo.", fix: "Pide `insights.cost.view`, o quédate en páginas que también muestran cantidades." },
                { code: "INSIGHTS_RANGE_TOO_LARGE", meaning: "Las fechas cubren más días de los que la organización permite.", fix: "Acorta el rango o agrega un filtro." },
                { code: "INSIGHTS_FEATURE_DISABLED", meaning: "Esa página de Análisis está apagada para la organización.", fix: "Un administrador la enciende en la configuración de Análisis." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Preguntas frecuentes",
          blocks: [
            {
              kind: "subheading",
              text: "¿Por qué dos monedas nunca se suman?",
            },
            {
              kind: "p",
              text: "Cada monto se queda en la moneda en que se pagó. Elige `Moneda` en los filtros para quedarte con una. Una moneda de reporte, si un administrador la define, agrega un total convertido aparte con la tasa vigente en la fecha de la recepción. Los montos sin tasa siguen en su moneda.",
            },
            {
              kind: "subheading",
              text: "¿Por qué una página está vacía?",
            },
            {
              kind: "p",
              text: "`Nada en este recorte.` significa que los filtros no dejan filas. La línea `Alcance` dice si ves toda la organización, un alcance de Análisis limitado o los sitios de tus permisos de rol. Pide a un administrador que revise el alcance cuando esa línea sea más estrecha de lo que esperabas.",
            },
            {
              kind: "subheading",
              text: "¿Dónde quedó la tabla de Balance del Panel de inicio?",
            },
            {
              kind: "p",
              text: "Vive bajo la pestaña `Balance` (y aún se abre desde `Ver balance` en una alerta de triage). La dirección `/counts` redirige allí.",
            },
          ],
        },
      ],
      related: ["dashboard", "procurement", "suppliers", "ledger", "replenishment", "compliance", "admin"],
      terms: [
        "balance-report",
        "moving-average-band",
        "balance-window",
        "ledger",
        "lot",
        "insights",
        "director",
        "data-scope",
        "committed-spend",
        "received-spend",
        "lot-cost",
        "consumed-cost",
        "days-of-cover",
        "excess-stock",
        "waste-rate",
        "ppv",
        "saved-view",
      ],
    },

    dashboard: {
      title: "Panel",
      summary:
        "Tu inicio operativo en el Panel: triage de lo que requiere atención hoy, existencias por sitio y galpón, lo disponible en tu ubicación de trabajo y — si tienes Análisis — las pestañas completas de compras, mes a mes, balance, desperdicio, vencimientos y análisis profundo.",
      audience:
        "Todos ven las existencias de trabajo y la situación de sus sitios. Las alertas son para gestores de inventario, aprobadores, directores y administradores. Las pestañas de Análisis necesitan `insights.view`.",
      sections: [
        {
          id: "overview",
          title: "Qué muestra el Panel",
          blocks: [
            {
              kind: "list",
              items: [
                "**Tarjetas de atención:** alertas sobre la banda este periodo, alertas bajo la banda el periodo pasado, productos sin existencias, y borradores de reposición en espera (con Reposición) o productos sin promedio todavía.",
                "**Lista de alertas:** una fila por producto, sitio y medida fuera de su rango habitual, con orientación y una acción.",
                "**Lotes por vencer** (Cumplimiento + Análisis): lotes de la primera ventana de vencimiento, con enlaces para actuar.",
                "**Situación de existencias:** existencia por sitio o galpón, con días de cobertura y estado.",
                "**Existencias de trabajo:** lo que hay en tu ubicación de trabajo ahora.",
                "**Pestañas de Análisis** (si tienes acceso): Resumen, Compras, Mes a mes, Existencias, Desperdicio, Vencimientos, Balance, Análisis profundo — ver la guía de Análisis para leer cada KPI, gráfico y tabla.",
              ],
            },
            {
              kind: "note",
              tone: "tip",
              text: "`Guardar esta página en PDF` en el Panel imprime las pestañas de Análisis activas como un informe de varias secciones. Las instrucciones completas de lectura de esas pestañas están en el manual de Análisis.",
            },
          ],
        },
        {
          id: "before",
          title: "Antes de empezar",
          blocks: [
            {
              kind: "list",
              items: [
                "Las existencias de trabajo aparecen después de elegir una ubicación de trabajo en el encabezado.",
                "Las alertas necesitan el rol `inventory_manager` o `approver` en un sitio, `insights.view`, o administrador de la organización. Sin ellos ves que las alertas están restringidas.",
                "Solo ves los sitios (y galpones) que tu organización te permite ver.",
                "Las pestañas de Análisis aparecen solo cuando Análisis está activo y tu rol puede verlas. Los administradores eligen qué pestañas están encendidas.",
              ],
            },
          ],
        },
        {
          id: "tabs",
          title: "Pestañas del Panel",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Resumen", required: false, text: "Tablero: fichas de atención, presión de existencias, cifras clave, tablas de cobertura, compras que subieron y líneas de compra vs uso." },
                { name: "Compras", required: false, text: "Gasto comprometido vs recibido, líneas vs uso, pagado frente a pedido." },
                { name: "Mes a mes", required: false, text: "Cuadrícula producto × mes con dinero, cantidad o conteos de compra." },
                { name: "Existencias", required: false, text: "Valor de inventario, tabla de cobertura y límites de escenario opcionales." },
                { name: "Desperdicio", required: false, text: "Costo de desperdicio, tasa vs meta y motivos." },
                { name: "Vencimientos", required: false, text: "Gráfico de exposición y lotes más próximos a vencer (con Cumplimiento)." },
                { name: "Balance", required: false, text: "Pedido / recibido / consumido vs banda de promedio móvil, con gráficos de historial y compras." },
                { name: "Análisis profundo", required: false, text: "Análisis financiero profundo configurado cuando el costo de Análisis está permitido." },
              ],
            },
            {
              kind: "p",
              text: "Abre `Ayuda → Análisis` (o el enlace de ayuda de Análisis desde una pestaña de Análisis) para la guía completa de cómo leer cada franja KPI, gráfico y tabla. Las secciones siguientes cubren el riel de triage del inicio, propio del Panel.",
            },
          ],
        },
        {
          id: "kpis",
          title: "Las tarjetas",
          blocks: [
            {
              kind: "fields",
              rows: [
                {
                  // Keys stay English: PanelTriage KpiExplainer matches these exactly in every locale.
                  name: "Above band",
                  required: true,
                  text: "Medidas más altas de lo habitual en el periodo actual.",
                },
                {
                  name: "Below band (last period)",
                  required: true,
                  text: "Medidas más bajas de lo habitual en el último periodo cerrado.",
                },
                {
                  name: "Out of stock",
                  required: true,
                  text: "Productos sin existencias y con uso reciente.",
                },
                {
                  name: "Waiting approval",
                  required: false,
                  text: "Solicitudes de reposición en borrador (Reposición activa).",
                },
                {
                  name: "No baseline yet",
                  required: false,
                  text: "Filas sin historial suficiente (los administradores ven cómo acortar la ventana).",
                },
              ],
            },
            {
              kind: "list",
              items: [
                "`Above band` abre Balance solo con alertas del periodo actual.",
                "`Below band (last period)` abre Balance del periodo anterior.",
                "`Out of stock` abre la pestaña Existencias.",
                "`Waiting approval` abre Reposición cuando ese módulo está activo.",
                "`No baseline yet` cuenta filas sin suficientes periodos cerrados para un promedio móvil.",
              ],
            },
            {
              kind: "note",
              tone: "tip",
              text: "Selecciona el ⓘ junto a cualquier tarjeta para leer su definición. Coincide con este manual. Qué tarjetas aparecen sigue la configuración de visualización de Análisis para el Panel.",
            },
          ],
        },
        {
          id: "triage",
          title: "Trabajar la lista de alertas",
          blocks: [
            {
              kind: "steps",
              items: [
                "Empieza arriba. Primero las alertas sobre la banda, luego las más lejos de su banda.",
                "Lee el encabezado producto · sitio, el nombre de la métrica (`Órdenes de compra`, `Recibido`, `Consumido`, `Consumo / compra`), la insignia Sobre/Bajo y el rango esperado (`{current} {uom}, esperado {lower}–{upper} {uom}`).",
                "Lee la orientación bajo la alerta — nombra qué revisar después.",
                "Selecciona el botón de acción. La pantalla destino se abre filtrada a ese producto y sitio.",
                "Usa Atrás para volver. Tus filtros se mantienen.",
              ],
            },
            {
              kind: "list",
              items: [
                "`Ver balance` abre el gráfico e historial de Balance de esa fila.",
                "Otras acciones: Abrir órdenes, Abrir libro, Abrir transferencias, Registrar consumo, Abrir producto, Reposición.",
                "Las filas de lotes por vencer enlazan a transferencias o consumo para ese producto y sitio, con `Ver los {n} lotes de esta ventana` hacia la pestaña Vencimientos.",
                "Cuando un módulo está apagado o fuera de tu rol, la acción aparece como texto explicativo en lugar de un enlace muerto.",
                "`Nada está fuera de su banda.` es el estado tranquilo — sin filas de alerta.",
              ],
            },
          ],
        },
        {
          id: "situation",
          title: "Situación de existencias",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Existencia", required: true, text: "Stock en el sitio o galpón, sumado desde el libro." },
                {
                  name: "Días de cobertura",
                  required: true,
                  text: "Existencia ÷ uso diario promedio (base definida por tu organización).",
                },
                { name: "Estado", required: true, text: "`Saludable`, `En riesgo`, `Exceso` o `Sin existencias`." },
              ],
            },
            {
              kind: "list",
              items: [
                "Cambia `Por sitio` / `Por galpón`.",
                "Selecciona un código de producto para abrir su página de catálogo, o `Abrir en Existencias` para la vista completa de Análisis con el mismo grano.",
              ],
            },
          ],
        },
        {
          id: "working-stock",
          title: "Panel de existencias de trabajo",
          blocks: [
            {
              kind: "list",
              items: [
                "Cada línea es un producto con cantidad positiva en la ubicación de trabajo, con su unidad de medida. Las tolvas mixtas (varios productos en una) son normales.",
                "Escribe en `Filtrar estas líneas…` para estrechar la lista por código o nombre.",
                "`Abrir en catálogo` abre la ficha de ese artículo.",
                "`Sin líneas con existencia positiva` significa que aún no se ha recibido nada aquí, o todo se consumió o transfirió.",
              ],
            },
            {
              kind: "note",
              tone: "tip",
              text: "¿Buscas un movimiento, orden o solicitud en lugar de un saldo? Usa la búsqueda del encabezado (`/`).",
            },
          ],
        },
        {
          id: "balance-window",
          title: "Ventana de balance",
          blocks: [
            {
              kind: "p",
              text: "El resumen encima de las alertas de Balance y en la pestaña Balance se lee, por ejemplo, `promedio móvil mensual de 3 periodos · banda ±25%`. Esa es la **ventana de balance** de tu organización.",
            },
            {
              kind: "list",
              items: [
                "Los administradores configuran los valores en Administración → Ventana de balance.",
                "En la pestaña Balance también puedes guardar un diseño personal (`Guardar mi panel`) para este navegador.",
                "Algunos productos o categorías pueden tener su propia banda; sus alertas muestran esa procedencia.",
              ],
            },
            {
              kind: "note",
              tone: "note",
              text: "Cambiar la ventana de la organización cambia las alertas para todos. Un panel personal guardado solo cambia cómo se abre Balance para ti.",
            },
          ],
        },
        {
          id: "balance",
          title: "Informe de balance",
          blocks: [
            {
              kind: "p",
              text: "Abre la pestaña `Balance` (o `Ver balance` desde una alerta). Obtienes fichas de alerta, el resumen de la ventana de promedio móvil, gráficos de historial de Balance y de Compras, compras que subieron (cuando está enlazado) y la tabla por producto y sitio.",
            },
            {
              kind: "list",
              items: [
                "Pedido / recibido / consumido (y el ratio opcional consumo/compra) se comparan con la banda de promedio móvil por producto y sitio.",
                "Recibido incluye recepciones de proveedor más transferencias entrantes de otros sitios.",
                "Una fila sin suficientes periodos cerrados es `Sin historial suficiente`. Las alertas empiezan después del historial (3 periodos por defecto).",
                "Los pasos completos para leer cada control, escala Y, zoom y columna están en `Ayuda → Análisis → Balance`.",
              ],
            },
          ],
        },
        {
          id: "filters",
          title: "Filtros del balance",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Periodo", required: true, text: "`Actual (en curso)` solo levanta alertas sobre la banda; `Último completo` incluye las bajo la banda." },
                { name: "Sitio / Producto / Etiquetas", required: false, text: "Estrecha qué filas de Balance se cargan." },
                { name: "Mostrar", required: false, text: "Qué columnas de métrica aparecen: todas, órdenes, recibido, consumido o solo ratio." },
                { name: "Solo alertas", required: false, text: "Oculta filas aún dentro de la banda." },
                { name: "Ventana de tiempo del gráfico", required: false, text: "Hasta dónde miran el historial de Balance y Compras, y cómo se agrupan las columnas (Alerta, Días, Semanas, Meses, Personalizado, Todo el historial)." },
              ],
            },
            {
              kind: "note",
              tone: "tip",
              text: "Los filtros compartidos de Análisis (sitio, categoría, fechas, moneda) también aplican desde la barra de filtros del Panel en Resumen y pestañas de análisis. Balance mantiene sus propios controles de periodo y métrica.",
            },
          ],
        },
        {
          id: "chart",
          title: "Gráficos de Balance",
          blocks: [
            {
              kind: "subheading",
              text: "Historial de Balance",
            },
            {
              kind: "list",
              items: [
                "Órdenes y recepciones se dibujan hacia arriba; el consumo hacia abajo.",
                "Escala Y: Totales, % base (banda normal de uso aprox. −75% a −125%), Δ o % periodo a periodo, o Log.",
                "Recorre o fija un periodo para enfocar la fila de la tabla; el zoom amplía periodos; arrastra el asa de altura para redimensionar.",
              ],
            },
            {
              kind: "subheading",
              text: "Compras",
            },
            {
              kind: "list",
              items: [
                "Una columna por periodo de la ventana (cero cuando no hubo pedido), por fecha de factura o confirmación.",
                "Alterna cantidad vs monto. La línea de tendencia y la banda sombreada coinciden con la ventana de promedio móvil de alertas.",
                "`Todo en vista` restablece el zoom para que ambos gráficos muestren la ventana completa.",
              ],
            },
            {
              kind: "p",
              text: "Ver `Ayuda → Análisis → Balance` para la leyenda completa del gráfico, avisos de alerta y el comportamiento de foco de la tabla.",
            },
          ],
        },
        {
          id: "statuses",
          title: "Estados",
          blocks: [
            {
              kind: "statuses",
              rows: [
                { status: "Sobre la banda", text: "La cantidad del periodo está por encima del borde superior de la banda." },
                { status: "Bajo la banda", text: "La cantidad está bajo la banda en un periodo cerrado." },
                { status: "Dentro de la banda", text: "Normal." },
                { status: "Sin historial suficiente", text: "Demasiados pocos periodos completos para calcular un promedio." },
                { status: "Sin existencias", text: "Nada en mano mientras el producto sigue en uso." },
                { status: "Saludable / En riesgo / Exceso", text: "Estados de cobertura en Situación de existencias y Existencias de Análisis." },
              ],
            },
            {
              kind: "note",
              tone: "note",
              text: "Mientras un periodo sigue abierto, solo se levantan alertas sobre la banda. Las alertas bajo la banda aparecen cuando el periodo cierra.",
            },
          ],
        },
        {
          id: "faq",
          title: "Preguntas frecuentes",
          blocks: [
            { kind: "subheading", text: "¿Dónde quedó la tabla de Balance?" },
            {
              kind: "p",
              text: "Es la pestaña `Balance` del Panel (o se abre desde `Ver balance`). La dirección antigua `/counts` sigue funcionando.",
            },
            { kind: "subheading", text: "¿Cómo leo los KPI de Resumen y la cuadrícula mes a mes?" },
            {
              kind: "p",
              text: "Abre `Ayuda → Análisis`. Las secciones cubren cómo leer cada tarjeta KPI, gráfico y tabla de esas pestañas.",
            },
            { kind: "subheading", text: "Veo menos sitios que antes." },
            {
              kind: "p",
              text: "Las alertas ahora siguen exactamente tu acceso a sitios. Pide a un administrador si falta un sitio.",
            },
            { kind: "subheading", text: "Las existencias de trabajo están vacías pero sé que hay stock." },
            {
              kind: "p",
              text: "Revisa la ubicación de trabajo: el stock vive en una tolva concreta. En modo simple, elige el galpón que recibió la mercancía. Con jerarquía de corrales/tolvas, elige la tolva exacta.",
            },
          ],
        },
      ],
      related: ["getting-started", "insights", "procurement", "consume", "admin"],
      terms: ["working-location", "stock-on-hand", "bin-contents", "balance-report", "moving-average-band", "balance-window"],
    },
    locations: {
      title: "Ubicaciones",
      summary:
        "Arma tu estructura física — granjas (sitios), edificios (galpones) y opcionalmente corrales y tolvas — donde se guarda y rastrea el stock.",
      audience: "Gestores de inventario y administradores de la organización.",
      sections: [
        {
          id: "overview",
          title: "Para qué sirve Ubicaciones",
          blocks: [
            { kind: "p", text: "Cada movimiento de stock ocurre en una ubicación. Las ubicaciones forman un árbol: `sitio → galpón → corral → tolva`. El stock se rastrea a nivel de tolva. Los roles se asignan por sitio." },
          ],
        },
        {
          id: "before",
          title: "Antes de empezar",
          blocks: [
            {
              kind: "list",
              items: [
                "Necesitas el rol `inventory_manager` o el permiso `locations.manage` (los administradores siempre lo tienen).",
                "Decide si necesitas corrales y tolvas. Por defecto la jerarquía es simple (sitio → galpón) y cada galpón recibe un almacenamiento por defecto. Un administrador puede activar `Jerarquía corral / tolva` en `Consola de admin → Módulos de la bancada`.",
              ],
            },
          ],
        },
        {
          id: "hierarchy",
          title: "Los dos modos",
          blocks: [
            {
              kind: "statuses",
              rows: [
                { status: "Simple (por defecto)", text: "Creas sitios y galpones. Al crear un galpón se crea su almacenamiento por defecto, así puede tener stock de inmediato. Las pantallas muestran solo sitio → galpón." },
                { status: "Jerarquía corral / tolva", text: "También creas corrales (áreas de animales dentro del galpón) y tolvas (puntos de almacenamiento). El selector de ubicación de trabajo ofrece corral y tolva. Cada galpón nuevo igual recibe su corral y tolva por defecto, que verás en el árbol." },
              ],
            },
            { kind: "p", text: "Sitio = granja. Galpón = edificio. Corral = área de un grupo de animales dentro del galpón. Tolva = punto de almacenamiento de alimento, medicamento o insumos donde se rastrea el stock." },
          ],
        },
        {
          id: "sites",
          title: "Crear un sitio (granja)",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Nombre (también es el código)", required: true, text: "Nombre de la granja, hasta 64 caracteres. También es el código único del sitio en tu organización." },
                { name: "País", required: true, text: "País de la granja, de la lista compartida." },
                { name: "Zona horaria", required: true, text: "Se habilita al elegir el país y se filtra a sus zonas. Es el reloj local de la granja — decide, por ejemplo, el día en que termina un periodo de retiro." },
              ],
            },
            { kind: "steps", items: ["Llena los tres campos.", "Haz clic en `Crear sitio`. Verás `Sitio creado.` y el sitio aparece en `Árbol actual`."] },
          ],
        },
        {
          id: "barns",
          title: "Crear un galpón (edificio)",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Seleccionar sitio", required: true, text: "Granja activa que tendrá el galpón." },
                { name: "Nombre (también es el código)", required: true, text: "Nombre del edificio, hasta 64 caracteres, único dentro del sitio." },
              ],
            },
            { kind: "p", text: "Haz clic en `Crear galpón`. En modo simple el mensaje es `Galpón creado (almacenamiento por defecto adjunto).`; con la jerarquía activa es `Galpón creado.`" },
          ],
        },
        {
          id: "pens-bins",
          title: "Crear corrales y tolvas (jerarquía activa)",
          blocks: [
            { kind: "p", text: "Estos dos formularios aparecen solo con la jerarquía corral/tolva activa." },
            {
              kind: "fields",
              rows: [
                { name: "Corral → Id del galpón", required: true, text: "Galpón padre, mostrado como `sitio · galpón`." },
                { name: "Corral → Código", required: false, text: "Código corto, único en el galpón. Vacío genera un código hex de 8." },
                { name: "Corral → Nombre", required: true, text: "Nombre del área de animales." },
                { name: "Tolva → Id del corral", required: true, text: "Corral padre, mostrado como `sitio · galpón · corral`." },
                { name: "Tolva → Código", required: false, text: "Código corto, único en el corral. Vacío genera un código hex de 8." },
                { name: "Tolva → Nombre", required: true, text: "Nombre del punto de almacenamiento." },
              ],
            },
          ],
        },
        {
          id: "tree",
          title: "Árbol actual, desactivar y activar",
          blocks: [
            {
              kind: "list",
              items: [
                "`Árbol actual` lista cada sitio con sus galpones (y corrales y tolvas con la jerarquía activa). Los nodos inactivos se marcan `inactivo`.",
                "`Desactivar sitio` / `Desactivar` retira un nodo y todo lo que tiene debajo: desactivar un sitio también retira sus galpones, corrales y tolvas. Desaparecen del selector de ubicación y de las listas, pero su historial queda intacto. Nada se borra definitivamente.",
                "`Activar sitio` / `Activar` recupera solo ese nodo. Sus hijos siguen inactivos; activa cada uno que necesites. Activar un galpón también restaura su almacenamiento por defecto.",
              ],
            },
            { kind: "note", tone: "warn", text: "Desactivar un nodo no mueve ni pone en cero su stock. Transfiere o consume lo que quede si de verdad se vacía el almacenamiento." },
          ],
        },
        {
          id: "rules",
          title: "Reglas que aplica el sistema",
          blocks: [
            {
              kind: "list",
              items: [
                "Los códigos son únicos dentro de su padre: sitio por organización, galpón por sitio, corral por galpón, tolva por corral.",
                "Una tolva puede guardar varios productos a la vez.",
                "Las asignaciones de rol son por sitio: crear un sitio no da acceso a nadie automáticamente. Asigna roles en `Consola de admin → Asignación de roles`.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Mensajes y cómo resolverlos",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "DUPLICATE_LOCATION_CODE", meaning: "Otra ubicación bajo el mismo padre ya usa ese nombre o código.", fix: "Elige otro nombre o código." },
                { code: "LOCATION_NOT_FOUND", meaning: "El padre elegido ya no existe en tu organización.", fix: "Recarga la página y elige de nuevo." },
                { code: "PEN_BIN_HIERARCHY_DISABLED", meaning: "No se pueden crear corrales ni tolvas con la jerarquía apagada.", fix: "Pide a un administrador que active `Jerarquía corral / tolva`." },
                { code: "FORBIDDEN", meaning: "Tus roles no permiten gestionar ubicaciones en ese sitio.", fix: "Pide el rol `inventory_manager` o el permiso `locations.manage` en ese sitio. Los administradores siempre lo tienen." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Preguntas frecuentes",
          blocks: [
            { kind: "subheading", text: "¿Puedo renombrar o borrar una ubicación?" },
            { kind: "p", text: "No desde esta pantalla. Desactívala y crea una nueva. El historial siempre queda ligado a la original." },
            { kind: "subheading", text: "¿Necesito corrales y tolvas?" },
            { kind: "p", text: "Solo si rastreas stock en varios puntos dentro de un galpón. Muchas granjas funcionan bien con el almacenamiento por defecto del galpón." },
          ],
        },
      ],
      related: ["getting-started", "admin", "procurement", "transfers"],
      terms: ["site", "barn", "pen", "bin", "default-storage", "pen-bin-hierarchy", "working-location", "soft-deactivate"],
    },

    suppliers: {
      title: "Proveedores",
      summary:
        "Registra los proveedores de los que compras. Aparecen en artículos del catálogo, órdenes de compra e ingreso de comprobante.",
      audience: "Gestores de inventario y administradores con `suppliers.manage`.",
      sections: [
        {
          id: "overview",
          title: "Para qué sirve esta pantalla",
          blocks: [
            {
              kind: "p",
              text: "`Proveedores` es el directorio de vendedores de la organización. Catálogo y Compras eligen de esta lista; ya no registran proveedores ahí.",
            },
          ],
        },
        {
          id: "before",
          title: "Antes de empezar",
          blocks: [
            {
              kind: "list",
              items: [
                "Necesitas el rol `inventory_manager` o el permiso `suppliers.manage` (los administradores siempre lo tienen).",
                "`catalog.manage` solo no abre esta pantalla.",
              ],
            },
          ],
        },
        {
          id: "register",
          title: "Registrar un proveedor",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Código", required: false, text: "Código del proveedor. Vacío genera un código hex de 8." },
                { name: "Nombre", required: true, text: "Nombre que se muestra en listas." },
                {
                  name: "Tipo de identificación",
                  required: false,
                  text: "Clase del número de identificación. La consola de administración define las opciones y el formato: alfanumérico, numérico, o numérico con dígito de verificación (de 9 a 15 dígitos, un guion y un dígito 0–9).",
                },
                {
                  name: "Número de identificación",
                  required: false,
                  text: "NIT, RUC u otro registro. Déjalo en blanco si no lo tienes.",
                },
                {
                  name: "Sector",
                  required: false,
                  text: "Sector en el que trabaja. Las sugerencias salen de sectores ya guardados. Escribe uno nuevo para registrarlo.",
                },
                {
                  name: "Contactos",
                  required: false,
                  text: "Personas o áreas. Teléfono, correo y página web son canales opcionales de cada contacto. Marca uno como principal; si no, el primero queda como principal.",
                },
              ],
            },
            {
              kind: "p",
              text: "Haz clic en `Registrar proveedor`. Queda disponible en artículos del catálogo, órdenes de compra e ingreso de comprobante.",
            },
          ],
        },
        {
          id: "list",
          title: "Proveedores registrados",
          blocks: [
            {
              kind: "list",
              items: [
                "Cada fila muestra nombre, código y el número de identificación o canales de contacto que guardaste.",
                "`Editar datos` cambia el número de identificación y los contactos. Dejarlos en blanco los borra.",
                "Usa el interruptor activo para desactivar, o `Activar` para recuperar uno inactivo.",
                "Los inactivos siguen en esta lista pero salen de los selectores de catálogo y compras.",
              ],
            },
          ],
        },
        {
          id: "rules",
          title: "Reglas que aplica el sistema",
          blocks: [
            {
              kind: "list",
              items: [
                "Los códigos de proveedor son únicos por organización.",
                "El tipo de identificación, el número, el sector, los contactos y cada canal (teléfono, correo, página web) son opcionales.",
                "Un contacto guardado necesita nombre o al menos un canal. Solo uno puede ser el principal.",
                "Crear un proveedor requiere `suppliers.manage`.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Errores que puedes ver",
          blocks: [
            {
              kind: "errors",
              rows: [
                {
                  code: "DUPLICATE_SUPPLIER_CODE",
                  meaning: "Ya existe un proveedor con ese código.",
                  fix: "Usa otro código, o activa el proveedor existente.",
                },
                {
                  code: "AUTHORIZATION_DENIED",
                  meaning: "Tus concesiones no incluyen `suppliers.manage`.",
                  fix: "Pide acceso a un administrador de la organización.",
                },
                {
                  code: "INVALID_SUPPLIER_CONTACT",
                  meaning: "El correo o la página web no sirven, o hay más de un contacto marcado como principal.",
                  fix: "Corrige el canal, o déjalo en blanco. Marca un solo contacto principal.",
                },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Preguntas frecuentes",
          blocks: [
            { kind: "subheading", text: "¿Dónde quedó Registrar proveedor en Catálogo?" },
            {
              kind: "p",
              text: "Se movió aquí. Abre `Proveedores` en la barra lateral, o sigue `Registrar proveedores` desde el formulario de artículo del catálogo cuando la lista esté vacía.",
            },
          ],
        },
      ],
      related: ["catalog", "procurement", "receipt-intake"],
      terms: ["supplier", "soft-deactivate"],
    },

    catalog: {
      title: "Catálogo",
      summary:
        "Define productos de referencia canónicos (incluidos atributos médicos como VFD y días de retiro) y crea los artículos de proveedor que pides, recibes y consumes. Registra vendedores primero en `Proveedores`.",
      audience: "Gestores de inventario y administradores de la organización.",
      sections: [
        {
          id: "overview",
          title: "Cómo se organiza el catálogo",
          blocks: [
            {
              kind: "list",
              items: [
                "**Proveedor:** quien te vende (se gestiona en la pantalla `Proveedores`).",
                "**Producto de referencia:** la identidad canónica de un producto — qué es (clase, unidad base, etapa, datos médicos). Un producto puede comprarse a varios proveedores.",
                "**Artículo de proveedor (SKU):** el artículo inventariable y pedible ligado a un producto de referencia, normalmente la oferta de un proveedor (incluida la presentación de empaque). Órdenes, recepciones, consumos y stock usan artículos de proveedor.",
              ],
            },
          ],
        },
        {
          id: "before",
          title: "Antes de empezar",
          blocks: [
            {
              kind: "list",
              items: [
                "Necesitas el rol `inventory_manager` o el permiso `catalog.manage` (los administradores siempre lo tienen).",
                "Deben existir unidades de medida. Si la lista `UdM base` dice `No hay unidades configuradas`, un administrador debe cargarlas o crearlas en `Consola de admin → Unidades de medida` (enlace `Abrir catálogo de UdM`).",
                "Registra vendedores en `Proveedores` (`suppliers.manage`) antes de asociarlos a artículos.",
              ],
            },
            { kind: "p", text: "Orden recomendado: registrar proveedores → crear productos de referencia → crear artículos de proveedor." },
          ],
        },
        {
          id: "products",
          title: "Crear un producto de referencia",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Código", required: false, text: "Código del producto. Vacío genera uno hex de 8. También se usa para generar códigos de artículos." },
                { name: "Nombre", required: true, text: "Nombre del producto." },
                { name: "Clase", required: true, text: "`Insumo`, `Ingrediente de alimento` o `Producto médico`. Médico habilita los campos médicos. La clase no se puede cambiar después." },
                { name: "UdM base", required: true, text: "Unidad de inventario del catálogo de UdM, mostrada como `código (tipo) — nombre`. Toda cantidad del libro para este producto usa esta unidad." },
                { name: "Aplicabilidad por etapa", required: false, text: "Etapa productiva: `Ambos`, `Ceba` o `Cría`." },
                { name: "Características", required: false, text: "Texto libre que describe el producto (composición, forma, rasgos). Aplica a todas las clases." },
                { name: "Modo de uso", required: false, text: "Instrucciones de aplicación o uso." },
                { name: "Advertencias", required: false, text: "Notas de seguridad, manejo u otras precauciones." },
              ],
            },
            { kind: "p", text: "Haz clic en `Crear producto`. Verás `Producto de referencia creado.`" },
          ],
        },
        {
          id: "medical",
          title: "Campos de producto médico",
          blocks: [
            { kind: "p", text: "Aparecen solo cuando `Clase` es `Producto médico`." },
            {
              kind: "fields",
              rows: [
                { name: "Principio activo", required: false, text: "Principio activo (buscable)." },
                { name: "Requiere VFD", required: false, text: "Márcalo cuando la ley exige autorización escrita del veterinario (VFD). Consumir pedirá entonces un VFD explícito en cada línea de este producto — nunca se elige solo." },
                { name: "Días de retiro", required: false, text: "Días mínimos tras la última dosis antes de despachar animales. Entero, 0 o más. Lo usa la autorización de retiro en Cumplimiento." },
                { name: "Condición de almacenamiento", required: false, text: "`Ambiente`, `Refrigerado` o `Congelado`." },
                { name: "Programa controlado (opcional)", required: false, text: "Etiqueta de sustancia controlada, si aplica. Déjalo vacío si no aplica." },
              ],
            },
            { kind: "note", tone: "warn", text: "Los lotes médicos deben tener fecha de vencimiento al recibirlos en Compras." },
          ],
        },
        {
          id: "items",
          title: "Crear un artículo de proveedor (SKU)",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Producto de referencia", required: true, text: "El producto canónico que representa." },
                { name: "Presentación", required: false, text: "Cantidad de empaque (solo número); el símbolo de la UdM base del producto seleccionado aparece al lado (se guarda p. ej. como `100 ml`). Distintos proveedores pueden ofrecer distintos tamaños de empaque." },
                { name: "Proveedor", required: false, text: "Proveedor preferido. Regístralo en `Proveedores` si falta." },
                { name: "SKU del proveedor", required: false, text: "Código del proveedor en la factura." },
                { name: "Código", required: false, text: "Código del artículo. Vacío usa el código del producto más 8 caracteres hexadecimales al azar (por ejemplo `CORN-1a2b3c4d`)." },
              ],
            },
            { kind: "p", text: "Haz clic en `Crear artículo`. Verás `Artículo de proveedor creado.` El artículo hereda la clase y la unidad base del producto; la presentación se define en el artículo." },
          ],
        },
        {
          id: "lists",
          title: "Listas de productos y artículos",
          blocks: [
            {
              kind: "list",
              items: [
                "`Productos de referencia` lista cada producto con edición (lápiz) e interruptor activo. La fila indica si hay características / modo de uso / advertencias. Editar abre un formulario en línea para nombre, etapa, textos descriptivos y campos médicos. Código, clase y UdM base quedan fijos. Desactivar conserva el historial; los inactivos siguen visibles con la etiqueta `Inactivo`.",
                "`Artículos de proveedor / SKUs` muestra código, producto de referencia y proveedor, con `Ver` (detalle) y `Desactivar`.",
                "`Desactivar` en un artículo lo retira del trabajo nuevo, pero conserva historial y stock. Los desactivados ya no aparecen en esta lista.",
              ],
            },
          ],
        },
        {
          id: "item-detail",
          title: "Página de detalle del artículo",
          blocks: [
            { kind: "p", text: "`Ver` abre `/catalog/items/<id>`. Muestra código, clase, UdM base, estado y, si existen, presentación, etapa, SKU del proveedor, precio unitario, principio activo, requisito de VFD, días de retiro y condición de almacenamiento." },
            {
              kind: "list",
              items: [
                "`Balance de este producto` abre el informe de balance del Panel filtrado a este artículo.",
                "`Volver al catálogo` regresa a la lista; `Balance` abre el Panel.",
              ],
            },
          ],
        },
        {
          id: "rules",
          title: "Reglas que aplica el sistema",
          blocks: [
            {
              kind: "list",
              items: [
                "Un artículo toma la clase de su producto de referencia, y la clase queda fija. Para reclasificar, crea un producto de referencia nuevo con la clase correcta, registra un artículo nuevo bajo él y desactiva el artículo anterior.",
                "Los artículos nunca se borran, para que el historial conserve una identidad estable.",
                "Las cantidades deben usar una unidad del mismo tipo que la unidad base. Si la base es de dosis, no puedes consumir en kg o L.",
                "Los códigos son únicos por organización para proveedores, productos y artículos.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Mensajes y cómo resolverlos",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "DUPLICATE_INVENTORY_ITEM_CODE", meaning: "Ya existe un artículo con ese código.", fix: "Usa otro código o déjalo vacío para generarlo." },
                { code: "DUPLICATE_REFERENCE_PRODUCT_CODE", meaning: "Ya existe un producto con ese código.", fix: "Usa otro código." },
                { code: "DUPLICATE_REFERENCE_PRODUCT_NAME", meaning: "Ya existe un producto con ese nombre (sin distinguir mayúsculas, incluidos inactivos).", fix: "Usa otro nombre exacto." },
                { code: "DUPLICATE_SUPPLIER_CODE", meaning: "Ya existe un proveedor con ese código.", fix: "Usa otro código o selecciona el proveedor existente." },
                { code: "UOM_UNKNOWN / UOM_INACTIVE", meaning: "La unidad no está en el catálogo de UdM o fue desactivada.", fix: "Pide a un administrador crearla o reactivarla en `Unidades de medida`." },
                { code: "MEDICAL_ATTRIBUTES_REQUIRED", meaning: "A un producto médico le faltan datos médicos obligatorios.", fix: "Llena los campos médicos y envía de nuevo." },
                { code: "INVALID_STORAGE_CONDITION / INVALID_STAGE_APPLICABILITY / INVALID_ITEM_CLASS", meaning: "Un valor está fuera de las opciones permitidas.", fix: "Elige un valor de la lista." },
                { code: "REFERENCE_PRODUCT_NOT_FOUND", meaning: "El producto elegido ya no existe.", fix: "Recarga y elige de nuevo." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Preguntas frecuentes",
          blocks: [
            { kind: "subheading", text: "¿Por qué dos niveles (producto y artículo)?" },
            { kind: "p", text: "El mismo medicamento puede comprarse a varios proveedores en distintas presentaciones. El producto de referencia mantiene una identidad para informes y cumplimiento; cada artículo de proveedor es lo que realmente almacenas." },
          ],
        },
      ],
      related: ["suppliers", "admin", "procurement", "consume", "compliance", "feed-mill"],
      terms: ["reference-product", "inventory-item", "item-class", "supplier", "supplier-sku", "base-uom", "uom", "uom-type", "presentation", "stage-applicability", "characteristics", "how-to-apply", "warnings", "active-ingredient", "medical-product", "vfd", "withdrawal-period", "storage-condition", "controlled-schedule", "soft-deactivate"],
    },

    consume: {
      title: "Consumir",
      summary:
        "Registra el uso de alimento, medicamentos e insumos desde la tolva de tu ubicación de trabajo. Puedes consumir varios productos en un envío; los medicamentos controlados requieren un VFD explícito.",
      audience: "Gestores de inventario y personal de granja con el permiso `stock.consume`.",
      sections: [
        {
          id: "overview",
          title: "Qué hace Consumir",
          blocks: [
            { kind: "p", text: "Consumir escribe movimientos negativos en el libro que reducen el stock de la tolva de trabajo. Un envío puede incluir varias líneas. O todas las líneas se registran, o no se escribe nada." },
          ],
        },
        {
          id: "before",
          title: "Antes de empezar",
          blocks: [
            {
              kind: "list",
              items: [
                "Necesitas `inventory_manager` o el permiso `stock.consume` en el sitio.",
                "Elige una ubicación de trabajo en el encabezado. Mientras no lo hagas, la pantalla muestra `Selecciona un galpón (o tolva) en el encabezado primero.` y el botón está desactivado.",
                "Los productos deben tener stock en esa tolva (recibido en Compras o transferido).",
                "Para productos marcados `Requiere VFD`, debe existir un VFD válido en Cumplimiento.",
              ],
            },
          ],
        },
        {
          id: "modes",
          title: "Modo FEFO y modo por lote",
          blocks: [
            {
              kind: "statuses",
              rows: [
                { status: "Consumir por FEFO", text: "Por defecto. El sistema elige los lotes: vencimiento más próximo primero y, si empatan, la recepción más antigua. Los lotes sin fecha de vencimiento se usan al final. Una línea puede descontar de varios lotes." },
                { status: "Consumir por lote comprado", text: "Cuando un administrador apaga `Consumir por FEFO`. Cada línea debe indicar el lote comprado del que descuenta, y no pasa a otros lotes." },
              ],
            },
            { kind: "p", text: "El título de la página indica qué modo está activo." },
          ],
        },
        {
          id: "screen",
          title: "Campos de la pantalla",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Tolva", required: true, text: "Aparece arriba; es la tolva de la ubicación de trabajo." },
                { name: "Occurred at (optional)", required: false, text: "Cuándo ocurrió el uso. Vacío = ahora (hora del servidor, UTC). Importa para la validez del VFD, que se verifica en este momento." },
                { name: "Artículo", required: true, text: "El producto, mostrado como `código — nombre`." },
                { name: "Lote comprado (obligatorio)", required: true, text: "Solo en modo por lote. Lista los lotes en existencia de este artículo en la tolva. `No hay lotes en existencia para este artículo en la tolva seleccionada.` significa que no hay de dónde descontar." },
                { name: "Cantidad", required: true, text: "Mayor que cero." },
                { name: "UdM", required: true, text: "Por defecto la unidad base del artículo; solo se ofrecen unidades del mismo tipo." },
                { name: "VFD (obligatorio)", required: true, text: "Solo para productos que requieren VFD. Elige el VFD, mostrado como `código de autorización v<versión>`." },
              ],
            },
            { kind: "p", text: "`Agregar producto` añade una línea; `Quitar` elimina una línea (si hay más de una). `Consumir todas las líneas` envía." },
          ],
        },
        {
          id: "steps",
          title: "Paso a paso: registrar un consumo",
          blocks: [
            {
              kind: "steps",
              items: [
                "Fija la ubicación de trabajo en el galpón o tolva de donde descuentas.",
                "Abre `Consumir`.",
                "Opcionalmente fija `Occurred at` si registras un uso pasado.",
                "En `Línea 1`, elige el artículo, escribe cantidad y unidad. En modo por lote, elige el lote comprado. Para productos con VFD, elige el VFD.",
                "Haz clic en `Agregar producto` por cada producto adicional.",
                "Haz clic en `Consumir todas las líneas` y confirma el resumen en el diálogo.",
                "El mensaje verde indica cuántos movimientos se registraron y lista los ids `txn`. Guárdalos por si necesitas una corrección.",
              ],
            },
          ],
        },
        {
          id: "vfd",
          title: "Consumir medicamentos con VFD",
          blocks: [
            {
              kind: "list",
              items: [
                "Un VFD nunca se elige por ti, aunque exista solo uno. Debes seleccionarlo en cada línea.",
                "El VFD debe ser del mismo artículo médico, no estar revocado y ser válido en `Occurred at`.",
                "La unidad del consumo debe coincidir con la unidad de dosis del VFD.",
                "El total consumido bajo un VFD no puede superar su límite de dosis. Alcanzarlo exactamente está permitido.",
                "La lista muestra todos los VFD de tu organización, no solo los de este producto. Elige uno emitido para este producto y vigente en `Occurred at`; cualquier otro se rechaza con `VFD_NOT_APPLICABLE`. Si ninguno aplica, usa el enlace `Emitir uno` para ir a Cumplimiento.",
              ],
            },
          ],
        },
        {
          id: "rules",
          title: "Reglas que aplica el sistema",
          blocks: [
            {
              kind: "list",
              items: [
                "El stock nunca queda negativo. Si la tolva no tiene suficiente, no se escribe nada.",
                "Los consumos simultáneos se ordenan, así dos personas no pueden sobregirar el mismo lote.",
                "Un consumo no se edita. Para deshacer un error, reviértelo en `Correcciones de libro` con el id `txn` y vuelve a consumir con los valores correctos.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Mensajes y cómo resolverlos",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "INSUFFICIENT_STOCK", meaning: "La tolva no tiene suficiente de ese artículo.", fix: "Revisa la ubicación de trabajo y la cantidad; recibe o transfiere stock primero." },
                { code: "VFD_AUTHORIZATION_REQUIRED", meaning: "El producto requiere VFD y no se eligió ninguno.", fix: "Elige un VFD en esa línea, o emite uno en Cumplimiento (`Abrir Cumplimiento para emitir o seleccionar un VFD`)." },
                { code: "VFD_NOT_APPLICABLE", meaning: "El VFD está revocado, vencido, aún no es válido en `Occurred at`, o es de otro producto.", fix: "Elige un VFD válido para este producto en ese momento, o pide uno nuevo al veterinario." },
                { code: "DOSE_LIMIT_EXCEEDED", meaning: "Esta cantidad superaría el límite de dosis del VFD.", fix: "Reduce la cantidad o pide al veterinario un VFD modificado." },
                { code: "DOSE_UOM_MISMATCH", meaning: "La unidad del consumo difiere de la unidad de dosis del VFD.", fix: "Consume en la unidad de dosis del VFD." },
                { code: "EXPLICIT_LOT_REQUIRED", meaning: "FEFO está apagado, así que hay que elegir lote.", fix: "Elige el lote comprado en cada línea." },
                { code: "EXPLICIT_LOT_NOT_ALLOWED", meaning: "FEFO está activo, así que los lotes se eligen solos.", fix: "Recarga la página; la configuración cambió." },
                { code: "UOM_TYPE_MISMATCH", meaning: "El tipo de la unidad difiere de la unidad base.", fix: "Elige una unidad del mismo tipo." },
                { code: "IDEMPOTENCY_KEY_CONFLICT", meaning: "El formulario se reenvió con datos cambiados.", fix: "Envía de nuevo; se crea una clave de envío nueva automáticamente." },
                { code: "FORBIDDEN", meaning: "Sin permiso de consumo en este sitio.", fix: "Cambia la ubicación de trabajo o pide una asignación." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Preguntas frecuentes",
          blocks: [
            { kind: "subheading", text: "¿Puedo registrar mermas aquí?" },
            { kind: "p", text: "Esta pantalla registra consumo. La merma es otro tipo de movimiento que esta bancada aún no registra." },
            { kind: "subheading", text: "¿Qué lote se usó en modo FEFO?" },
            { kind: "p", text: "Busca el id `txn` en la búsqueda del encabezado o en Correcciones de libro para ver el lote de cada movimiento." },
          ],
        },
      ],
      related: ["compliance", "ledger", "procurement", "dashboard"],
      terms: ["consumption", "fefo", "lot", "expiry-date", "vfd", "dose-limit", "working-location", "ledger-transaction", "txn-id", "uom-type"],
    },

    procurement: {
      title: "Compras",
      summary:
        "Crea solicitudes de compra, apruébalas, conviértelas en órdenes de compra, confirma órdenes, adjunta facturas y recibe mercancía al stock. Recibir aquí es la única forma de que el stock entre a una tolva.",
      audience: "Gestores de inventario, aprobadores y usuarios con los roles aislados de solicitudes, órdenes o recepción.",
      sections: [
        {
          id: "overview",
          title: "El flujo de compras",
          blocks: [
            {
              kind: "steps",
              items: [
                "Un trabajador crea una **solicitud** de lo que el galpón necesita (sin proveedor ni precio).",
                "Un aprobador la **aprueba** o **rechaza**.",
                "Un usuario de órdenes **convierte** la solicitud aprobada en una **orden de compra** (OC) con proveedor, número de OC y precios — o crea una OC directamente.",
                "El usuario de órdenes **confirma** la OC, dejando sus líneas disponibles para la llegada.",
                "Cuando llega la mercancía, quien recibe **recibe** cada línea en la tolva de trabajo. Esto crea un lote y un movimiento positivo en el libro.",
              ],
            },
          ],
        },
        {
          id: "before",
          title: "Antes de empezar",
          blocks: [
            {
              kind: "list",
              items: [
                "Elige una ubicación de trabajo (sitio y galpón). El sitio es la granja de la orden; el galpón o tolva es donde llega la mercancía.",
                "Los proveedores y artículos deben existir en el Catálogo.",
                "Tus permisos se verifican en el sitio de la ubicación de trabajo, así que las pestañas pueden cambiar al cambiar de granja.",
              ],
            },
          ],
        },
        {
          id: "tabs",
          title: "Pestañas y quién las ve",
          blocks: [
            {
              kind: "statuses",
              rows: [
                { status: "Solicitudes", text: "Con `procurement.requests` o `procurement.approve`. URL: `/procurement?tab=requests`." },
                { status: "Órdenes", text: "Con `procurement.orders`. URL: `/procurement`." },
                { status: "Recibir en sitio", text: "Con `procurement.receive`. URL: `/procurement?tab=receive`." },
              ],
            },
            { kind: "p", text: "Si abres una pestaña que no puedes usar, la página cambia a la primera que sí puedes." },
          ],
        },
        {
          id: "requests",
          access: MODULE_ACCESS.procurementRequests,
          title: "Solicitudes: crear y decidir",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Solicitud para sitio", required: true, text: "Tomado de la ubicación de trabajo. Elige una en el encabezado primero." },
                { name: "Producto", required: true, text: "Producto canónico que necesita el galpón (no un SKU de proveedor)." },
                { name: "Cant. solicitada", required: true, text: "Cantidad en la unidad base del producto." },
                { name: "UdM (del producto)", required: true, text: "Solo lectura: la unidad base del producto." },
                { name: "Nota (opcional)", required: false, text: "Contexto para el aprobador, p. ej. faltante en galpón o grupo animal." },
              ],
            },
            { kind: "p", text: "Haz clic en `Enviar solicitud`. Aparece en la `Bandeja de solicitudes` como `draft`." },
            {
              kind: "list",
              items: [
                "`Filtro de estado`: `Pendiente de aprobación` (draft), `Listas para OC` (approved) o `Rechazadas / canceladas / convertidas`.",
                "Cada solicitud muestra id corto, estado, versión (`v1`, `v2`…), número de líneas y nota, seguidas de sus líneas.",
                "`Aprobar` / `Rechazar`: solo borradores, para usuarios con `procurement.approve`.",
                "`Cancelar`: solicitudes en borrador o aprobadas.",
                "`Convertir a OC`: solicitudes aprobadas, para usuarios con `procurement.orders`.",
              ],
            },
          ],
        },
        {
          id: "convert",
          access: MODULE_ACCESS.procurementOrders,
          title: "Convertir una solicitud aprobada en OC",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Proveedor", required: true, text: "Quien cumplirá la orden. Filtra los artículos sugeridos." },
                { name: "Número de OC", required: true, text: "Tu referencia de OC. Única en la organización." },
                { name: "Ref. factura proveedor", required: false, text: "Número de factura del documento del proveedor, p. ej. `BIO 20267`." },
                { name: "Comprobantes / facturas", required: false, text: "Archivos a adjuntar (ver Adjuntos)." },
                { name: "Moneda", required: true, text: "Moneda ISO para todas las líneas." },
                { name: "Artículo de proveedor · L<n>", required: true, text: "SKU sugerido para el producto y proveedor; puedes elegir otro artículo compatible." },
                { name: "Costo unitario · L<n>", required: true, text: "Un precio por cada línea de la solicitud." },
              ],
            },
            { kind: "p", text: "Haz clic en `Crear OC desde solicitud`. La solicitud pasa a `converted` y aparece una OC nueva en `Órdenes` como `DRAFT`. Confírmala allí antes de recibir." },
          ],
        },
        {
          id: "orders",
          access: MODULE_ACCESS.procurementOrders,
          title: "Órdenes: crear, confirmar, cancelar",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Proveedor", required: true, text: "Si la lista está vacía, usa `Registrar proveedores` en la pantalla `Proveedores`." },
                { name: "Orden para sitio", required: true, text: "Al crear, se toma de la ubicación de trabajo. En el detalle de una OC en borrador puedes cambiarlo con `Cambiar sitio` hasta que un aprobador confirme la orden." },
                { name: "Número de OC", required: true, text: "Referencia única." },
                { name: "Ref. factura proveedor", required: false, text: "Número de factura, si lo tienes." },
                { name: "Comprobantes / facturas", required: false, text: "Archivos a adjuntar." },
                { name: "Artículo", required: true, text: "El artículo pedido." },
                { name: "Cant. pedida", required: true, text: "Cantidad en la unidad indicada." },
                { name: "UdM", required: true, text: "Unidad de la línea." },
                { name: "Costo unitario", required: true, text: "Precio por unidad." },
                { name: "Moneda", required: true, text: "Moneda ISO." },
              ],
            },
            {
              kind: "list",
              items: [
                "`Crear OC` guarda una orden `DRAFT` con una línea.",
                "`Confirmar` (solo borradores) deja las líneas listas para recibir. Una OC confirmada no se confirma de nuevo.",
                "`Cancelar línea` (solo borradores) cancela una línea.",
                "`Cancelar OC` aparece en órdenes en borrador o confirmadas sin nada recibido.",
                "El ícono de la hoja de la orden abre el detalle. Ahí, en borrador, puedes corregir `Orden para sitio` y la fecha de compra. Tras confirmar, el sitio queda fijo.",
                "El ícono de llegada salta a la pestaña de recepción en órdenes confirmadas, y no aparece cuando Recibir en sitio está apagado. En ese caso, confirmar una orden recibe todas sus líneas en el sitio de forma automática, con la cantidad y el costo pedidos, en el galpón elegido en la captura de recibos (o en el primer contenedor predeterminado del sitio) y sin fecha de vencimiento.",
                "Cada línea muestra `L<n> · artículo · recibido/pedido unidad · estado de línea`.",
              ],
            },
          ],
        },
        {
          id: "attachments",
          access: MODULE_ACCESS.procurementOrders,
          title: "Adjuntar comprobantes y facturas",
          blocks: [
            {
              kind: "list",
              items: [
                "Se aceptan PDF, JPEG, PNG o WebP, hasta 10 MB cada uno. Puedes subir varios a la vez.",
                "Adjunta al crear o convertir una OC, o después con `Adjuntar comprobante` en la orden de la lista.",
                "`Abrir` muestra un archivo; `Quitar` elimina el adjunto.",
                "Si la OC se guarda pero falla una carga verás `La orden de compra se guardó, pero un comprobante no se pudo subir.` Adjúntalo de nuevo desde la lista.",
              ],
            },
          ],
        },
        {
          id: "receive",
          access: MODULE_ACCESS.procurementReceive,
          title: "Recibir en sitio",
          blocks: [
            { kind: "p", text: "`Ubicación de llegada` muestra el sitio y la tolva del encabezado. Cambia la ubicación de trabajo para recibir en otro galpón o tolva de la misma granja." },
            {
              kind: "fields",
              rows: [
                { name: "Línea de OC confirmada", required: true, text: "Mostrada como `<número de OC> L<n> · artículo · recibido/pedido`, por ejemplo `PO-1001 L1 · CORN · 0/500`. Solo aparecen líneas de OC confirmadas y no canceladas." },
                { name: "Cantidad", required: true, text: "Lo que llega ahora. Las recepciones parciales y repetidas son normales." },
                { name: "UdM", required: false, text: "Vacío usa la unidad de la línea." },
                { name: "Costo unitario (por defecto de la línea)", required: false, text: "El costo real a la llegada. Vacío usa el precio de la línea." },
                { name: "Moneda", required: false, text: "Empieza en `USD`; no sigue a la línea de la OC. Cámbiala si la línea tiene otra moneda." },
                { name: "Código de lote (opcional — 8 hex si vacío)", required: false, text: "Lote del proveedor. Vacío genera un código hex de 8." },
                { name: "Fecha de vencimiento", required: false, text: "Obligatoria para productos médicos; muy recomendable para perecederos. Alimenta FEFO y las alertas de vencimiento." },
              ],
            },
            { kind: "p", text: "Haz clic en `Recibir lote`. En un solo paso el sistema crea el lote, registra la recepción con su costo real y añade un movimiento positivo al libro. El mensaje muestra el id `txn`." },
          ],
        },
        {
          id: "statuses",
          title: "Estados",
          blocks: [
            { kind: "subheading", text: "Solicitud de compra" },
            {
              kind: "statuses",
              rows: [
                { status: "draft", text: "Pendiente de aprobación." },
                { status: "approved", text: "Lista para convertir en OC." },
                { status: "rejected", text: "Rechazada por un aprobador. Final." },
                { status: "cancelled", text: "Retirada. Final." },
                { status: "converted", text: "Convertida en OC. Final." },
              ],
            },
            { kind: "subheading", text: "Orden de compra (calculado, nunca escrito)" },
            {
              kind: "statuses",
              rows: [
                { status: "DRAFT", text: "Editable; líneas aún no recibibles." },
                { status: "CONFIRMED", text: "Líneas recibibles; nada recibido aún." },
                { status: "PARTIALLY_RECEIVED", text: "Algunas líneas abiertas recibidas parcial o totalmente." },
                { status: "FULLY_RECEIVED", text: "Todas las líneas abiertas completas. Se ignoran las canceladas." },
                { status: "CANCELLED", text: "La OC se canceló; sus líneas también quedan canceladas y ya no se pueden recibir. Final." },
              ],
            },
            { kind: "subheading", text: "Línea de OC" },
            {
              kind: "statuses",
              rows: [
                { status: "UNRECEIVED", text: "Nada recibido." },
                { status: "PARTIALLY_RECEIVED", text: "Recibido menos de lo pedido." },
                { status: "FULLY_RECEIVED", text: "Recibido exactamente lo pedido." },
                { status: "OVER_RECEIVED", text: "Recibido más de lo pedido. Permitido, pero marcado." },
                { status: "CANCELLED", text: "Línea cancelada; se ignora para el avance." },
              ],
            },
          ],
        },
        {
          id: "rules",
          title: "Reglas que aplica el sistema",
          blocks: [
            {
              kind: "list",
              items: [
                "El stock entra solo por una recepción de línea de OC. No hay recepciones fuera de OC.",
                "La sobre-recepción se acepta y se marca `OVER_RECEIVED`, nunca se recorta en silencio.",
                "La tolva de recepción debe pertenecer al sitio destino de la OC.",
                "El costo de recepción se captura a la llegada y se conserva, aunque los precios cambien después.",
                "Las decisiones sobre solicitudes usan versiones. Si otra persona decidió antes, verás `STALE_VERSION`; recarga e intenta de nuevo.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Mensajes y cómo resolverlos",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "DUPLICATE_PO_NUMBER", meaning: "Ese número de OC ya se usa.", fix: "Escribe otro número de OC." },
                { code: "PO_ALREADY_CONFIRMED", meaning: "La OC ya está confirmada.", fix: "Recarga la lista." },
                { code: "PO_NOT_CONFIRMED", meaning: "Intentaste recibir una línea de una OC sin confirmar.", fix: "Confirma la OC en Órdenes primero." },
                { code: "PO_LINE_CANCELLED", meaning: "Esa línea fue cancelada.", fix: "Elige otra línea o crea una OC nueva." },
                { code: "PURCHASE_ORDER_CANCEL_CONFLICT", meaning: "La OC no se puede cancelar, normalmente porque ya se recibió algo.", fix: "Revierte las recepciones en Correcciones de libro si fueron un error; si no, conserva la OC." },
                { code: "PURCHASE_ORDER_ALREADY_CANCELLED", meaning: "La OC ya estaba cancelada.", fix: "Recarga la lista." },
                { code: "RECEIVE_BIN_OUTSIDE_DESTINATION_SITE", meaning: "La tolva de trabajo no está en la granja de la OC.", fix: "Cambia la ubicación de trabajo a un galpón o tolva del sitio de la OC." },
                { code: "MEDICAL_LOT_EXPIRY_REQUIRED", meaning: "Los lotes médicos requieren vencimiento.", fix: "Llena `Fecha de vencimiento`." },
                { code: "ACTUAL_RECEIPT_COST_REQUIRED", meaning: "No había costo real para la recepción.", fix: "Escribe `Costo unitario` y `Moneda`." },
                { code: "PURCHASE_REQUEST_NOT_APPROVED", meaning: "Solo se convierten solicitudes aprobadas.", fix: "Apruébala primero, o recarga." },
                { code: "PURCHASE_REQUEST_STATE_CONFLICT", meaning: "La solicitud ya no está en un estado que permita la acción.", fix: "Recarga la bandeja." },
                { code: "STALE_VERSION", meaning: "Otra persona cambió la solicitud después de que la cargaste.", fix: "Recarga y decide de nuevo." },
                { code: "ATTACHMENT_INVALID", meaning: "Tipo o tamaño de archivo no aceptado.", fix: "Usa PDF, JPEG, PNG o WebP de hasta 10 MB." },
                { code: "ATTACHMENT_NOT_FOUND", meaning: "El adjunto ya fue quitado.", fix: "Actualiza la lista de órdenes." },
                { code: "FORBIDDEN", meaning: "Tu rol en este sitio no cubre esta pestaña o acción.", fix: "Cambia la ubicación de trabajo o pide el rol de compras adecuado." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Preguntas frecuentes",
          blocks: [
            { kind: "subheading", text: "No veo líneas en `Recibir en sitio`." },
            { kind: "p", text: "`No hay líneas confirmadas para recibir. Confirma una OC en la pestaña Órdenes primero.` significa que no hay OC confirmada para esta granja. Confirma una en la pestaña Órdenes y revisa que la ubicación de trabajo esté en el sitio de la OC." },
            { kind: "subheading", text: "¿Cómo agrego una segunda línea a una OC?" },
            { kind: "p", text: "No desde la pantalla. Los formularios de solicitud y de OC guardan una sola línea cada uno. Para varios artículos, crea una OC por artículo." },
          ],
        },
      ],
      related: ["catalog", "receipt-intake", "replenishment", "ledger", "dashboard"],
      terms: ["purchase-request", "purchase-order", "po-line", "po-receipt", "over-receipt", "receipt-attachment", "supplier-invoice-ref", "lot", "lot-code", "expiry-date", "optimistic-version", "procurement-roles"],
    },

    "receipt-intake": {
      title: "Ingreso de comprobante",
      summary:
        "Guarda el PDF de la factura del proveedor como evidencia, revisa lo que el sistema extrajo y sigue el estado del ingreso. Esta pantalla nunca cambia el stock.",
      audience: "Gestores de inventario y usuarios con el permiso `receipts.intake`.",
      sections: [
        {
          id: "overview",
          title: "Qué hace Ingreso de comprobante",
          blocks: [
            { kind: "p", text: "Eliges proveedor, sitio y galpón, y subes el PDF original del proveedor. El archivo se conserva sin cambios como evidencia (con su huella SHA-256) y un proceso en segundo plano lo lee. El stock solo se agrega por `Compras → Recibir en sitio`." },
          ],
        },
        {
          id: "before",
          title: "Antes de empezar",
          blocks: [
            {
              kind: "list",
              items: [
                "Necesitas `inventory_manager` o `receipts.intake`.",
                "El proveedor debe estar registrado en el Catálogo. El botón `Cargar comprobante` queda desactivado hasta que exista al menos un proveedor.",
                "El sitio y el galpón deben estar activos.",
              ],
            },
          ],
        },
        {
          id: "steps",
          title: "Paso a paso: conservar un PDF",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Proveedor", required: true, text: "Proveedor de la factura. El nombre impreso en el PDF no reemplaza esta elección." },
                { name: "Sitio", required: true, text: "Granja que será dueña de la orden de compra cuando el ingreso se finalice." },
                { name: "Galpón", required: true, text: "Contexto del galpón para la recepción. Se preselecciona el primero activo. La tolva se elige después, en la revisión." },
                { name: "PDF del proveedor", required: true, text: "Un PDF, máximo 10 MB y 40 páginas." },
              ],
            },
            {
              kind: "steps",
              items: [
                "Llena los cuatro campos.",
                "Haz clic en `Cargar comprobante`. El botón muestra `Guardando…`.",
                "Aparecen los paneles `Evidencia guardada` y `PDF original`. Mientras el estado sea `extracting`, la pantalla se actualiza sola cada pocos segundos (`Leyendo el PDF. El inventario no cambia.`).",
                "Cuando el estado es `En revisión`, quien cargó el PDF revisa la evidencia y pulsa `Cargar OC`. Eso abre una orden sin confirmar, pendiente de revisión en Compras → Órdenes. Terminar la lectura no crea la orden y el inventario no cambia.",
              ],
            },
          ],
        },
        {
          id: "result",
          title: "Leer el resultado",
          blocks: [
            {
              kind: "list",
              items: [
                "`Estado`: en qué etapa está el ingreso (ver Estados).",
                "Nombre de archivo, `Páginas` y huella `SHA-256` del original guardado.",
                "`Números de factura` encontrados en el documento.",
                "`Códigos de bloqueo`: razones por las que la revisión está bloqueada, con `La revisión sigue bloqueada hasta que el límite de página o factura quede claro.`",
                "`Líneas extraídas`: líneas de texto crudo con su página (`p1`, `p2`…).",
                "`Totales`: montos encontrados con sus etiquetas.",
                "`PDF original`: vista previa del archivo guardado.",
                "`Cargar OC`: solo para quien cargó el comprobante, cuando el estado es `En revisión` y la extracción no está bloqueada. La orden queda pendiente de revisión.",
                "`Cancelar ingreso`: mientras el ingreso está cargado, en revisión, fallido o pendiente de aprobación y la orden sigue sin confirmar. Cancelar retira esa orden y borra el PDF, así que el mismo archivo se puede volver a cargar.",
                "`Cambiar proveedor`: mientras el comprobante está en revisión o pendiente de aprobación y la orden aún no está aprobada. La orden pasa al proveedor elegido y las líneas que ya tenía quedan anuladas.",
                "`Cambiar sitio`: en los mismos estados, elige otro sitio y galpón y pulsa `Cambiar sitio`. Actualiza el comprobante y la OC en borrador vinculada. Después de que el aprobador confirme la orden, sitio y galpón quedan fijos.",
              ],
            },
          ],
        },
        {
          id: "states",
          title: "Estados del ingreso",
          blocks: [
            {
              kind: "statuses",
              rows: [
                { status: "uploaded", text: "PDF guardado; extracción en cola." },
                { status: "extracting", text: "Un proceso está leyendo el PDF." },
                { status: "needs_review", text: "Extracción terminada. Quien cargó el comprobante puede pulsar `Cargar OC`; la orden queda pendiente de revisión." },
                { status: "pending_approval", text: "La orden de compra se cargó y espera aprobación en Compras → Órdenes. El PDF permanece aquí." },
                { status: "approved_for_apply", text: "La orden de compra fue aprobada. El comprobante queda como evidencia." },
                { status: "finalized", text: "Cerrado. Final. Aún no se alcanza desde esta pantalla." },
                { status: "failed", text: "La extracción falló. En esta pantalla puedes cancelarla; reintentar no se ofrece aquí." },
                { status: "cancelled", text: "Eliminado por quien lo cargó. Se borran el PDF y los registros del ingreso." },
                { status: "cancelled_by_approver", text: "El aprobador canceló la orden de compra. El comprobante y su PDF permanecen. Quien lo cargó (o un admin) puede pulsar `Volver a leer` para volver a parsear el PDF." },
              ],
            },
          ],
        },
        {
          id: "rules",
          title: "Reglas que aplica el sistema",
          blocks: [
            {
              kind: "list",
              items: [
                "Nada aquí cambia stock, lotes ni el libro.",
                "La orden de compra solo se abre cuando quien cargó el comprobante pulsa `Cargar OC`. Queda sin confirmar.",
                "Sitio, galpón y proveedor se pueden corregir mientras el ingreso está en revisión o pendiente de aprobación; después de que el aprobador confirme la OC, quedan fijos.",
                "El archivo original se conserva tal como se subió; el mismo documento no puede guardarse dos veces mientras ese ingreso exista.",
                "Cancelar un ingreso retira la orden si aún no está confirmada y borra el PDF. Una orden confirmada se conserva, y también su comprobante. El sistema guarda quién lo canceló y de qué archivo se trataba.",
                "Si el aprobador cancela la orden de compra, el comprobante sigue en la lista como cancelado por el aprobador y el PDF se conserva. `Volver a leer` reactiva la orden en borrador y vuelve a parsear el PDF antes de la revisión.",
                "Si adjuntar el PDF falla, el borrador vacío se elimina automáticamente.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Mensajes y cómo resolverlos",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "Ese PDF supera los 10 MB.", meaning: "Se verifica en el navegador antes de subir.", fix: "Comprime o divide el PDF." },
                { code: "RECEIPT_PDF_INVALID", meaning: "El archivo no es un PDF legible o supera el límite de páginas.", fix: "Vuelve a exportar el PDF (máximo 40 páginas) e intenta de nuevo." },
                { code: "DUPLICATE_RECEIPT_DOCUMENT", meaning: "Este mismo documento ya se guardó.", fix: "Busca el ingreso existente en lugar de subirlo otra vez." },
                { code: "RECEIPT_IMPORT_ILLEGAL_TRANSITION / RECEIPT_IMPORT_STATE_CONFLICT", meaning: "El ingreso ya no está en un estado que permita la acción (por ejemplo cancelar uno finalizado).", fix: "Recarga para ver el estado actual." },
                { code: "RECEIPT_IMPORT_BLOCKED", meaning: "La revisión está bloqueada por los códigos listados.", fix: "Resuelve el problema de límite de página o factura, o cancela y sube un PDF limpio." },
                { code: "SUPPLIER_NOT_FOUND", meaning: "El proveedor elegido ya no existe.", fix: "Recarga y elige de nuevo." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Preguntas frecuentes",
          blocks: [
            { kind: "subheading", text: "Conservé el PDF — ¿por qué no subió el stock?" },
            { kind: "p", text: "Por diseño. El ingreso de comprobante es solo evidencia. Recibe la mercancía contra una línea de OC confirmada en Compras." },
          ],
        },
      ],
      related: ["procurement", "catalog"],
      terms: ["receipt-import", "supplier", "supplier-invoice-ref", "po-receipt"],
    },

    transfers: {
      title: "Transferencias",
      summary:
        "Mueve un lote completo de una tolva a otra en dos pasos — iniciar y completar — generando exactamente dos movimientos iguales en el libro.",
      audience: "Gestores de inventario y usuarios con `transfers.manage`.",
      sections: [
        {
          id: "overview",
          title: "Qué hace Transferencias",
          blocks: [
            { kind: "p", text: "Una transferencia reubica un lote completo. Iniciar no escribe nada en el libro. Completar escribe dos movimientos en un solo paso — `transfer_out` en el origen y `transfer_in` en el destino, mismo artículo, lote y cantidad — y mueve el lote a la tolva destino." },
          ],
        },
        {
          id: "before",
          title: "Antes de empezar",
          blocks: [
            {
              kind: "list",
              items: [
                "Necesitas `inventory_manager` o `transfers.manage`, y el módulo debe estar activo en tu organización.",
                "Necesitas el id (UUID) del lote a mover, de su recepción o de un resultado de búsqueda del libro.",
                "Opcionalmente fija la ubicación de trabajo en la tolva origen; será la `Tolva origen` por defecto.",
              ],
            },
          ],
        },
        {
          id: "screen",
          title: "Campos de la pantalla",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Artículo", required: true, text: "El artículo del lote." },
                { name: "Id de lote", required: true, text: "UUID completo del lote a mover." },
                { name: "Tolva origen", required: false, text: "Dónde está el lote; por defecto la ubicación de trabajo. Las tolvas se muestran como códigos `sitio/galpón/corral/tolva`." },
                { name: "Tolva destino", required: true, text: "A dónde va. Debe ser distinta del origen." },
                { name: "Cantidad", required: true, text: "Debe ser igual a toda la existencia del lote en el origen." },
                { name: "UdM", required: true, text: "Unidad de la cantidad." },
                { name: "Initiated at (optional)", required: false, text: "Vacío = ahora (UTC)." },
              ],
            },
          ],
        },
        {
          id: "steps",
          title: "Paso a paso: mover un lote",
          blocks: [
            {
              kind: "steps",
              items: [
                "Llena el formulario y haz clic en `Iniciar`. Verás `Transferencia iniciada.` y aparece en la lista como `initiated`.",
                "Cuando la mercancía se haya movido físicamente, haz clic en `Completar` en esa transferencia.",
                "El mensaje muestra los ids `salida` y `entrada`, y la lista los muestra bajo la transferencia.",
                "Si el movimiento no ocurrirá, haz clic en `Cancelar`. No se escribe nada en el libro.",
              ],
            },
          ],
        },
        {
          id: "statuses",
          title: "Estados",
          blocks: [
            {
              kind: "statuses",
              rows: [
                { status: "initiated", text: "Planificada; no se movió stock y el lote no queda reservado. Puede completarse o cancelarse." },
                { status: "completed", text: "Dos movimientos escritos; el lote vive ahora en el destino. Final." },
                { status: "cancelled", text: "Abandonada; nada escrito. Final." },
              ],
            },
          ],
        },
        {
          id: "rules",
          title: "Reglas que aplica el sistema",
          blocks: [
            {
              kind: "list",
              items: [
                "Solo lotes completos: la cantidad debe igualar todo lo que el lote tiene en el origen, tanto al iniciar como al completar.",
                "Iniciar no reserva el stock. Si alguien consume del lote antes de completar, `Completar` falla; cancela e inicia de nuevo con la cantidad actual.",
                "Un lote solo puede tener una transferencia `initiated` a la vez.",
                "Origen y destino deben ser distintos.",
                "Solo las transferencias `initiated` pueden completarse o cancelarse.",
                "Completar es seguro de reintentar: repetirlo devuelve el mismo resultado y nunca escribe un segundo par de movimientos.",
                "Para deshacer una transferencia completada, crea otra transferencia de vuelta a la tolva original.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Mensajes y cómo resolverlos",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "FULL_LOT_TRANSFER_REQUIRED", meaning: "La cantidad difiere de la existencia del lote en el origen.", fix: "Escribe la existencia completa del lote." },
                { code: "SAME_BIN_TRANSFER", meaning: "Origen y destino son la misma tolva.", fix: "Elige otro destino." },
                { code: "INSUFFICIENT_STOCK", meaning: "El lote tiene en el origen menos de lo que pide la transferencia, a menudo porque se consumió parte después de iniciarla.", fix: "Cancela la transferencia e inicia una nueva con la cantidad actual del lote." },
                { code: "TRANSFER_STATE_CONFLICT", meaning: "La transferencia ya está completada o cancelada, o el lote ya tiene una transferencia iniciada.", fix: "Recarga la lista; completa o cancela primero la transferencia abierta." },
                { code: "TRANSFER_NOT_FOUND", meaning: "No existe una transferencia con ese id; o, al iniciar, el lote no existe, es de otro producto o no está en la tolva de origen.", fix: "Recarga la lista y revisa producto, lote y tolva de origen." },
                { code: "MODULE_DISABLED", meaning: "Transferencias está apagado en la organización.", fix: "Pide a un administrador que lo active." },
                { code: "FORBIDDEN", meaning: "Sin permiso de transferencias en ese sitio.", fix: "Pide una asignación en los sitios de origen y destino." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Preguntas frecuentes",
          blocks: [
            { kind: "subheading", text: "¿Puedo mover medio lote?" },
            { kind: "p", text: "No en esta versión. Las transferencias siempre mueven el lote completo." },
          ],
        },
      ],
      related: ["locations", "ledger", "consume"],
      terms: ["transfer", "transfer-legs", "lot", "bin", "uuid"],
    },

    ledger: {
      title: "Correcciones de libro",
      summary:
        "Revierte movimientos de stock erróneos, corrige metadatos de órdenes de compra y traslados, y consulta la auditoría. Las filas originales del libro quedan visibles y sin cambios.",
      audience: "Gestores de inventario y usuarios con `ledger.correct`.",
      sections: [
        {
          id: "overview",
          title: "Por qué correcciones y no ediciones",
          blocks: [
            { kind: "p", text: "Las filas del libro son permanentes. Para corregir un movimiento equivocado registras una corrección: un `adjustment` nuevo que revierte por completo el original y queda vinculado a él. El stock se recalcula solo. Luego vuelves a registrar el movimiento con los valores correctos. El mismo permiso `ledger.correct` cubre metadatos de OC (cabecera/línea), metadatos de traslados y la pestaña Historial de auditoría." },
          ],
        },
        {
          id: "before",
          title: "Antes de empezar",
          blocks: [
            {
              kind: "list",
              items: [
                "Necesitas `inventory_manager` o un rol personalizado con `ledger.correct`, y el módulo debe estar activo en tu organización.",
                "Identifica el movimiento o documento equivocado: artículo, lote, tolva, id de OC/traslado, quién lo registró o su id `txn`.",
              ],
            },
          ],
        },
        {
          id: "search",
          title: "Encontrar el movimiento original",
          blocks: [
            {
              kind: "list",
              items: [
                "Escribe en `Buscar movimientos del libro`. Las palabras se combinan, por ejemplo `consume FEED jordan@`, `lot L-FEED`, `transfer BIN1`.",
                "Palabras de movimiento: `receive`, `consume`, `transfer`, `waste`, `adjust`.",
                "Pega un UUID de txn completo para coincidencia exacta.",
                "Cada resultado muestra tipo · artículo · cantidad y unidad · tolva · lote · quién lo registró · cuándo.",
                "Los resultados en gris marcados `Ya corregido — elige otra fila` no se pueden elegir.",
                "`Pegar un UUID de txn` abre un campo manual cuando ya tienes el UUID.",
              ],
            },
          ],
        },
        {
          id: "steps",
          title: "Paso a paso: registrar una corrección",
          blocks: [
            {
              kind: "steps",
              items: [
                "Busca y haz clic en el movimiento equivocado. Aparece en `Original seleccionado` con su id completo. Usa `Limpiar` para elegir otro.",
                "Revísalo con cuidado — la corrección revierte toda la cantidad.",
                "Haz clic en `Registrar corrección vinculada`.",
                "El panel de resultado muestra `txn original`, `txn corrección` y la `cant` revertida.",
                "Vuelve al módulo original y registra el movimiento correcto (por ejemplo Consumir con la cantidad correcta).",
              ],
            },
          ],
        },
        {
          id: "rules",
          title: "Reglas que aplica el sistema",
          blocks: [
            {
              kind: "list",
              items: [
                "Solo reversión completa — no hay correcciones parciales.",
                "Una corrección por movimiento original.",
                "Las correcciones nunca editan ni borran el original.",
                "Corregir un consumo con VFD también devuelve el margen de dosis de ese VFD, porque la reversión lleva la misma evidencia VFD.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Mensajes y cómo resolverlos",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "Se requiere movimiento original", meaning: "No se eligió ni pegó nada.", fix: "Elige un resultado o pega un UUID de txn." },
                { code: "LEDGER_TRANSACTION_NOT_FOUND", meaning: "No hay fila del libro con ese id en tu organización.", fix: "Copia el id de nuevo desde el mensaje de recepción, consumo o transferencia." },
                { code: "LEDGER_ALREADY_CORRECTED", meaning: "Ese movimiento ya tiene corrección.", fix: "Elige otro movimiento." },
                { code: "CORRECTION_QUANTITY_MISMATCH / LINKED_CORRECTION_REQUIRED", meaning: "La corrección debe revertir todo el original y quedar vinculada.", fix: "Regístrala desde esta pantalla, que siempre arma una reversión completa vinculada." },
                { code: "LEDGER_DOMAIN_ERROR", meaning: "La corrección no se puede publicar, por ejemplo `Correction target lot not found`: el lote del original ya no existe.", fix: "Revisa la ubicación y existencia actuales del lote; consulta al gestor de inventario." },
                { code: "MODULE_DISABLED", meaning: "Correcciones de libro está apagado.", fix: "Pide a un administrador que lo active." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Preguntas frecuentes",
          blocks: [
            { kind: "subheading", text: "Corregí la fila equivocada." },
            { kind: "p", text: "Vuelve a registrar el movimiento original en su módulo. Una corrección no se deshace con otra corrección del mismo original." },
          ],
        },
      ],
      related: ["consume", "procurement", "transfers"],
      terms: ["ledger", "ledger-transaction", "movement-type", "correction", "txn-id", "uuid"],
    },

    replenishment: {
      title: "Reposición",
      summary:
        "Define políticas de stock por artículo y tolva, deja que el sistema calcule puntos de reorden y cree solicitudes en borrador cuando el stock está bajo, y luego apruébalas, recházalas y despáchalas.",
      audience: "Gestores de inventario (políticas, evaluación, despacho) y aprobadores (decisiones).",
      sections: [
        {
          id: "overview",
          title: "Cómo funciona la reposición",
          blocks: [
            {
              kind: "steps",
              items: [
                "Un gestor de inventario guarda una política de stock para un artículo en una tolva.",
                "El sistema deriva el punto de reorden: demanda diaria promedio × días de lead time + stock de seguridad.",
                "La evaluación (cada hora en segundo plano, o a demanda) compara la existencia con el punto de reorden y crea una solicitud `draft` cuando el stock está en el punto o por debajo.",
                "Un aprobador aprueba o rechaza el borrador. Nada se aprueba automáticamente.",
                "Un gestor de inventario despacha las solicitudes aprobadas.",
              ],
            },
          ],
        },
        {
          id: "before",
          title: "Antes de empezar",
          blocks: [
            {
              kind: "list",
              items: [
                "Políticas, evaluación y despacho requieren `inventory_manager` o `replenishment.manage`. Aprobar y rechazar requieren `approver` o `replenishment.approve`.",
                "El módulo debe estar activo en tu organización.",
                "Fija la ubicación de trabajo en la tolva de la política.",
              ],
            },
          ],
        },
        {
          id: "policy",
          access: MODULE_ACCESS.replenishmentManage,
          title: "Guardar una política de stock",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Artículo", required: true, text: "Artículo de la política." },
                { name: "UdM", required: true, text: "Unidad de la demanda y del stock de seguridad." },
                { name: "Demanda diaria prom.", required: true, text: "Unidades promedio consumidas por día en esta tolva." },
                { name: "Días de lead time", required: true, text: "Días hasta que llega la reposición (0 o más). Se permiten fracciones, p. ej. `2.5`." },
                { name: "Stock de seguridad", required: true, text: "Colchón sobre el stock de ciclo mientras esperas." },
              ],
            },
            { kind: "p", text: "Haz clic en `Guardar política`. Guardar de nuevo para el mismo artículo y tolva actualiza la política. `Políticas activas` lista cada una como `artículo @ tolva` con `PR <n> <unidad> · seguridad <n> · LT <n>d`; las inactivas aparecen marcadas `inactivo`." },
            { kind: "note", tone: "note", text: "El punto de reorden (PR) siempre se calcula y no se puede escribir." },
          ],
        },
        {
          id: "evaluate",
          access: MODULE_ACCESS.replenishmentManage,
          title: "Evaluar políticas",
          blocks: [
            { kind: "p", text: "Haz clic en `Evaluar políticas` para revisar ahora. El resultado dice `Evaluadas N políticas · creados N borradores · omitidos N duplicados. Los borradores no se aprueban solos.` Una política nunca tiene más de un borrador abierto, así que las evaluaciones repetidas la omiten." },
          ],
        },
        {
          id: "requests",
          title: "Aprobar, rechazar, despachar",
          blocks: [
            {
              kind: "list",
              items: [
                "Cada solicitud muestra id corto, estado, versión y `Sugerir <cantidad>`.",
                "`Aprobar` / `Rechazar` aparecen en borradores.",
                "`Despachar` aparece en solicitudes aprobadas.",
                "Despachar registra la decisión; crea la orden de compra real en Compras.",
              ],
            },
          ],
        },
        {
          id: "statuses",
          title: "Estados",
          blocks: [
            {
              kind: "statuses",
              rows: [
                { status: "draft", text: "Creada por la evaluación; esperando decisión." },
                { status: "approved", text: "Aprobada por una persona; lista para despachar." },
                { status: "rejected", text: "Rechazada. Final." },
                { status: "dispatched", text: "Despachada. Final." },
              ],
            },
          ],
        },
        {
          id: "rules",
          title: "Reglas que aplica el sistema",
          blocks: [
            {
              kind: "list",
              items: [
                "Los borradores nunca se aprueban solos, y nada se despacha sin aprobación.",
                "Las decisiones usan la versión de la solicitud: si otra persona decidió antes, verás `STALE_VERSION` y la lista se recarga.",
                "Despachar requiere `inventory_manager` o el permiso `replenishment.manage` en el sitio de la solicitud.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Mensajes y cómo resolverlos",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "Se requiere ubicación de trabajo", meaning: "No hay tolva elegida para la política.", fix: "Elige un galpón o tolva en el encabezado." },
                { code: "STALE_VERSION", meaning: "Otra persona decidió esta solicitud.", fix: "Revisa la lista recargada y actúa de nuevo si hace falta." },
                { code: "DISPATCH_NOT_APPROVED", meaning: "Solo se despachan solicitudes aprobadas.", fix: "Pide a un aprobador que la apruebe primero." },
                { code: "REPLENISHMENT_STATE_CONFLICT", meaning: "La solicitud ya no está en un estado que permita la acción.", fix: "Recarga." },
                { code: "INVALID_STOCK_POLICY_INPUT", meaning: "Un valor de la política no es válido (por ejemplo negativo).", fix: "Escribe números en cero o positivos." },
                { code: "MODULE_DISABLED", meaning: "Reposición está apagado.", fix: "Pide a un administrador que lo active." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Preguntas frecuentes",
          blocks: [
            { kind: "subheading", text: "¿Cómo elijo la demanda y el stock de seguridad?" },
            { kind: "p", text: "Usa las cantidades consumidas del Panel en periodos recientes para estimar la demanda diaria, y fija el stock de seguridad para cubrir retrasos de entrega." },
          ],
        },
      ],
      related: ["procurement", "dashboard", "consume"],
      terms: ["stock-policy", "reorder-point", "average-daily-demand", "lead-time", "safety-stock", "replenishment-request", "dispatch", "optimistic-version"],
    },

    compliance: {
      title: "Cumplimiento",
      summary:
        "Gestiona Veterinary Feed Directives (VFD): crea grupos animales, emite y revoca VFD, carga evidencia histórica y calcula la autorización de retiro antes de despachar animales.",
      audience: "Veterinarios y gestores de inventario.",
      sections: [
        {
          id: "overview",
          title: "Qué cubre Cumplimiento",
          blocks: [
            { kind: "p", text: "Un VFD es la autorización legal que une un veterinario, un artículo médico, un grupo animal, una ventana de validez y un límite de dosis. Consumir verifica el VFD antes de escribir nada. Cumplimiento también responde dos preguntas de auditoría: ¿este uso estaba autorizado? y ¿cuándo pueden despacharse estos animales?" },
          ],
        },
        {
          id: "before",
          title: "Antes de empezar",
          blocks: [
            {
              kind: "list",
              items: [
                "Necesitas `veterinarian` o un rol personalizado con `compliance.read` / `compliance.write` en el sitio (los administradores siempre lo tienen), y el módulo debe estar activo. `inventory_manager` solo no abre Cumplimiento: otorga un permiso de cumplimiento o el rol veterinarian.",
                "El artículo médico debe existir en el Catálogo como `Producto médico`. Marca `Requiere VFD` allí en los productos que lo necesitan.",
                "La zona horaria de cada sitio (fijada en Ubicaciones) es el reloj de la granja para el retiro.",
              ],
            },
            { kind: "note", tone: "note", text: "Los grupos animales y VFD se listan para el primer sitio de tu lista de ubicaciones." },
          ],
        },
        {
          id: "animal-groups",
          title: "Crear un grupo animal",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Sitio", required: true, text: "Granja donde se gestiona el grupo." },
                { name: "Código", required: false, text: "Código del grupo. Vacío = código hex de 8." },
                { name: "Nombre", required: true, text: "Nombre del rebaño o lote." },
              ],
            },
            { kind: "p", text: "Haz clic en `Crear`. Los límites de dosis se controlan por grupo animal." },
          ],
        },
        {
          id: "issue-vfd",
          title: "Emitir un VFD",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Código de autorización", required: true, text: "Código oficial de autorización del veterinario." },
                { name: "Artículo médico", required: true, text: "Solo se listan productos médicos." },
                { name: "Grupo animal", required: true, text: "Grupo que cubre el VFD." },
                { name: "Límite de dosis", required: true, text: "Dosis total máxima permitida, en la unidad de dosis." },
                { name: "UdM de dosis", required: true, text: "Unidad del límite (p. ej. mg, mL, dosis). El consumo debe usar esta unidad." },
                { name: "Válido desde (optional)", required: false, text: "Inicio de la validez, en la hora local de tu navegador. Vacío = la hora actual del servidor (UTC)." },
                { name: "Válido hasta", required: true, text: "Fin de la validez, hora local." },
              ],
            },
            { kind: "p", text: "Haz clic en `Emitir VFD`. Verás `VFD emitido (fila de versión inmutable).`" },
          ],
        },
        {
          id: "vfd-list",
          title: "Lista de VFD y revocación",
          blocks: [
            {
              kind: "list",
              items: [
                "Cada VFD muestra `código de autorización v<versión>`, y `revocado` cuando corresponde.",
                "`Revocar` termina la autorización desde ahora. La ventana de validez original se conserva como historial (`VFD revocado (ventana de validez sin cambios).`).",
                "Para cambiar un VFD, emite una versión nueva con el mismo código de autorización. Las versiones existentes nunca se editan.",
              ],
            },
          ],
        },
        {
          id: "evidence",
          title: "Cargar evidencia VFD",
          blocks: [
            {
              kind: "steps",
              items: [
                "Pega el id del VFD (UUID) en `Id de VFD`.",
                "Haz clic en `Cargar`. El panel muestra la autorización guardada y cada consumo registrado bajo ella, reconstruidos desde los hechos guardados.",
              ],
            },
          ],
        },
        {
          id: "withdrawal",
          title: "Calcular la autorización de retiro",
          blocks: [
            {
              kind: "steps",
              items: [
                "Elige el `Grupo animal` y el `Artículo`.",
                "Haz clic en `Calcular`. El resultado se calcula en vivo desde los consumos y los días de retiro del producto, en la zona horaria del sitio.",
              ],
            },
            { kind: "note", tone: "warn", text: "La fecha de liberación es la fecha del último tratamiento más el periodo de retiro, considerando todos los tratamientos aplicables. No existe una marca guardada de \"listo para despachar\" — calcúlala siempre antes de despachar." },
          ],
        },
        {
          id: "expiry-exposure",
          title: "Exposición a vencimientos",
          blocks: [
            {
              kind: "p",
              text: "Con Cumplimiento activo, Análisis muestra el valor de las existencias que vencen dentro de las ventanas de tu organización y el valor ya vencido. Las ventanas, el horizonte de la revisión diaria y la inclusión de alimento con fecha se definen en `Consola de admin → Cumplimiento → Exposición a vencimientos`. Los lotes sin fecha siguen en la lista. Ver `insights#expiry`.",
            },
          ],
        },
        {
          id: "rules",
          title: "Reglas que aplica el sistema",
          blocks: [
            {
              kind: "list",
              items: [
                "El consumo controlado por VFD exige un VFD elegido explícitamente y válido al momento del uso. Los VFD nunca se eligen solos, aunque se superpongan.",
                "Los límites de dosis se verifican antes de guardar y se protegen contra uso simultáneo. Alcanzar el límite exacto está permitido; superarlo se rechaza.",
                "Las versiones de VFD son inmutables; la revocación se registra una vez y nunca reescribe la ventana de validez.",
                "Procesos en segundo plano alertan de VFD próximos a vencer y de consumos que se acercan al límite de dosis (80% por defecto).",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Mensajes y cómo resolverlos",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "VFD_NOT_FOUND / VFD_EVIDENCE_NOT_FOUND", meaning: "No existe un VFD con ese id.", fix: "Revisa el UUID pegado." },
                { code: "VFD_ALREADY_REVOKED", meaning: "El VFD ya estaba revocado.", fix: "Recarga la lista." },
                { code: "ANIMAL_GROUP_NOT_FOUND", meaning: "El grupo ya no existe.", fix: "Recarga y elige de nuevo." },
                { code: "DUPLICATE_ANIMAL_GROUP_CODE", meaning: "Ya existe un grupo con ese código.", fix: "Usa otro código." },
                { code: "MODULE_DISABLED", meaning: "Cumplimiento está apagado.", fix: "Pide a un administrador que lo active." },
                { code: "FORBIDDEN", meaning: "Sin permiso de cumplimiento en ese sitio.", fix: "Pide el rol `veterinarian`, u otro rol con `compliance.manage`, en el sitio. `inventory_manager` solo no alcanza." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Preguntas frecuentes",
          blocks: [
            { kind: "subheading", text: "Dos VFD se superponen para el mismo grupo y producto. ¿Cuál se usa?" },
            { kind: "p", text: "El que elija quien consume. La dosis cuenta solo contra el VFD elegido." },
          ],
        },
      ],
      related: ["consume", "catalog", "locations", "ledger"],
      terms: ["vfd", "vfd-version", "vfd-revocation", "animal-group", "dose-limit", "withdrawal-period", "withdrawal-clearance", "vfd-evidence", "medical-product"],
    },

    "feed-storage": {
      title: "Almacenamiento de alimento",
      summary:
        "Controla el peso total de alimento entre bodegas de sacos y tolvas por sitio o galpón, recibe facturas de alimento, registra consumo validado y revisa señales de control.",
      audience: "Gestores de inventario, operadores de galpón, aprobadores y directores.",
      sections: [
        {
          id: "overview",
          title: "Para qué sirve Almacenamiento de alimento",
          blocks: [
            {
              kind: "p",
              text: "Cada movimiento de alimento registra el peso en masa canónica en el libro conservando la unidad ingresada (sacos, kg, ton, lb, L o m3). Esta vista suma los totales sin importar el contenedor y adapta sus pestañas al modo efectivo (Sacos, Tolvas o Ambos).",
            },
          ],
        },
        {
          id: "before",
          title: "Antes de empezar",
          blocks: [
            {
              kind: "list",
              items: [
                "Define el modo de almacenamiento en sitios/galpones y el tipo de ubicación (bodega de sacos o tolva con unidad fija de capacidad) en Ubicaciones.",
                "Configura el peso por saco en artículos de alimento y la densidad aparente (kg/L) en productos de referencia para tolvas de volumen en Catálogo.",
              ],
            },
          ],
        },
        {
          id: "storage",
          title: "Almacenamiento y transferencias de saco a tolva",
          blocks: [
            {
              kind: "p",
              text: "Las bodegas calculan sacos enteros más peso abierto. Las tolvas muestran porcentaje de llenado en su unidad fija. En sitios/galpones con modo Ambos, las transferencias parciales de saco a tolva crean un lote hijo trazable en la tolva.",
            },
          ],
        },
        {
          id: "receipts",
          title: "Ingresos de alimento",
          blocks: [
            {
              kind: "p",
              text: "Carga facturas PDF de alimento o recibe líneas de órdenes de compra confirmadas directamente en ubicaciones permitidas por el modo.",
            },
          ],
        },
        {
          id: "consume",
          title: "Consumo",
          blocks: [
            {
              kind: "p",
              text: "Las bodegas aceptan sacos o unidades de masa; las tolvas aceptan consumo solo en su unidad fija de capacidad. La vista previa convierte al peso base antes de enviar.",
            },
          ],
        },
        {
          id: "control",
          title: "Señales de control",
          blocks: [
            {
              kind: "p",
              text: "Revisa la razón consumo/compra, días de cobertura, sobre-recepciones (en peso y sacos) y variaciones de conteo o medición física.",
            },
          ],
        },
        {
          id: "rules",
          title: "Reglas de fallo seguro",
          blocks: [
            {
              kind: "list",
              items: [
                "Las tolvas de volumen muestran llenado no disponible si falta densidad aparente en algún producto almacenado.",
                "El ingreso o consumo por sacos se bloquea si falta el peso del saco en el artículo.",
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Preguntas frecuentes",
          blocks: [
            {
              kind: "p",
              text: "¿Cómo se manejan sacos abiertos? Se derivan del residuo de peso menor a un saco completo, sin registros separados.",
            },
          ],
        },
      ],
      related: ["locations", "catalog", "procurement", "consume", "transfers"],
      terms: ["item-class", "inventory-item", "lot"],
    },

    "feed-mill": {
      title: "Planta de alimento",
      summary:
        "Registra recetas de ración como versiones inmutables y los lotes de planta producidos con ellas. La producción de planta se mantiene separada del stock de granja.",
      audience: "Gestores de inventario y usuarios con `feed_mill.manage`.",
      sections: [
        {
          id: "overview",
          title: "Para qué sirve Planta de alimento",
          blocks: [
            { kind: "p", text: "Una ración es una versión de receta: nombre, número de versión, etapa objetivo y porcentajes de inclusión de ingredientes que suman 100. Un lote de planta registra lo que la planta produjo con una versión de ración. Un lote no es inventario de granja — no tiene saldo en tolva hasta que se recibe o transfiere a una tolva." },
          ],
        },
        {
          id: "before",
          title: "Antes de empezar",
          blocks: [
            {
              kind: "list",
              items: [
                "Necesitas `inventory_manager` o `feed_mill.manage`, y el módulo debe estar activo.",
                "Los ingredientes deben existir en el Catálogo con clase `Ingrediente de alimento`; solo esos se listan.",
              ],
            },
          ],
        },
        {
          id: "rations",
          title: "Crear una versión de ración",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Nombre", required: true, text: "Nombre de la ración." },
                { name: "Versión", required: false, text: "1 o más (por defecto 1). Increméntala cuando cambie la fórmula." },
                { name: "Etapa objetivo", required: true, text: "Etapa a la que apunta, p. ej. destete o finalización." },
                { name: "Ingrediente de alimento", required: true, text: "Ingrediente de la línea." },
                { name: "% inclusión", required: true, text: "Porcentaje del ingrediente. Las líneas deben sumar exactamente 100 (por defecto 100)." },
              ],
            },
            { kind: "p", text: "Haz clic en `Crear ración`. Verás `Versión de ración creada. Las líneas de inclusión deben sumar 100.`" },
            { kind: "note", tone: "note", text: "Este formulario crea una versión con una sola línea de ingrediente, por lo que su inclusión debe ser 100." },
          ],
        },
        {
          id: "batches",
          title: "Registrar un lote de planta",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Ración", required: true, text: "Versión usada, mostrada como `nombre v<versión>`." },
                { name: "Código de lote de planta", required: false, text: "Identidad del lote de planta, única en la organización. Vacío = código hex de 8." },
                { name: "Cantidad", required: true, text: "Cantidad producida." },
                { name: "UdM", required: true, text: "Unidad de la cantidad." },
                { name: "Produced at (optional)", required: false, text: "Vacío = ahora (UTC)." },
              ],
            },
            { kind: "p", text: "Haz clic en `Registrar lote`. Verás `Lote de planta registrado. No es inventario de granja hasta recibir/transferir.`" },
          ],
        },
        {
          id: "lists",
          title: "Listas de raciones y lotes",
          blocks: [
            {
              kind: "list",
              items: [
                "`Raciones` muestra `nombre v<versión> · etapa` con cada ingrediente y su porcentaje.",
                "`Lotes` muestra `código de lote · cantidad unidad`.",
              ],
            },
          ],
        },
        {
          id: "rules",
          title: "Reglas que aplica el sistema",
          blocks: [
            {
              kind: "list",
              items: [
                "Las versiones de ración y sus líneas no se editan; un cambio de receta es una versión nueva.",
                "Nombre + versión es único.",
                "Los porcentajes de inclusión deben sumar 100.",
                "Los lotes no se editan después de registrarlos.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Mensajes y cómo resolverlos",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "INCLUSION_TOTAL_MISMATCH", meaning: "Las líneas no suman 100%.", fix: "Fija `% inclusión` en 100 para una versión de un solo ingrediente." },
                { code: "DUPLICATE_RATION_VERSION", meaning: "Ese nombre y versión ya existen.", fix: "Incrementa el número de versión." },
                { code: "DUPLICATE_FEED_BATCH_LOT_CODE", meaning: "Ese código de lote de planta ya existe.", fix: "Usa otro código o déjalo vacío." },
                { code: "RATION_NOT_FOUND", meaning: "La ración ya no existe.", fix: "Recarga y elige de nuevo." },
                { code: "MODULE_DISABLED", meaning: "Planta de alimento está apagado.", fix: "Pide a un administrador que lo active." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Preguntas frecuentes",
          blocks: [
            { kind: "subheading", text: "¿Por qué un lote no aparece en existencias de trabajo?" },
            { kind: "p", text: "La producción de planta no es inventario de granja. El stock aparece en una tolva solo después de una recepción o transferencia." },
          ],
        },
      ],
      related: ["catalog", "procurement", "transfers"],
      terms: ["ration", "ration-line", "feed-batch", "mill-lot-code", "inventory-item"],
    },

    admin: {
      title: "Consola de admin",
      summary:
        "Administración de la organización: resumen de tu acceso, configuración y módulos, ventana de balance, usuarios, solicitudes de acceso, asignación de roles, roles personalizados, unidades de medida y tipos de identificación de proveedores.",
      audience: "Administradores de la organización. Los gestores de inventario también pueden abrir Asignación de roles.",
      sections: [
        {
          id: "overview",
          title: "Qué contiene la Consola de admin",
          blocks: [
            {
              kind: "list",
              items: [
                "`/admin` — resumen de acceso, enlaces de administración, preferencias y mosaicos de módulos (incluye ventana de balance y política de conteo).",
                "`/admin/insights` — valores de Análisis, excepciones, umbrales, tarjetas KPI, páginas de inicio, alcance e historial.",
                "`/admin/users` — invitar y actualizar usuarios.",
                "`/admin/access-requests` — aprobar o rechazar a quienes pidieron unirse.",
                "`/admin/grants` — asignar roles en sitios y crear roles personalizados.",
                "`/admin/uom` — tipos de unidad y unidades de medida.",
                "`/admin/identifier-types` — clases de número de identificación de proveedores.",
              ],
            },
            { kind: "p", text: "Las subpáginas tienen un botón redondo de volver en el encabezado que regresa a la consola." },
          ],
        },
        {
          id: "before",
          title: "Antes de empezar",
          blocks: [
            {
              kind: "list",
              items: [
                "La consola, Usuarios, Solicitudes de acceso y Unidades de medida requieren `tenant_admin` (se muestra como Admin de la organización). Los demás ven `Se requiere acceso de admin`.",
                "La configuración de Análisis (`/admin/insights`) abre para quien tiene `insights.configure` o `insights.scope.assign` (los administradores de la organización tienen ambos).",
                "Asignación de roles también abre para gestores de inventario (abre `/admin/grants` directamente). Ellos asignan roles de sitio pegando el UUID del usuario; el directorio de usuarios y los roles personalizados son solo para administradores.",
              ],
            },
          ],
        },
        {
          id: "console",
          access: MODULE_ACCESS.adminConsole,
          title: "Administración y preferencias",
          blocks: [
            {
              kind: "list",
              items: [
                "Los mosaicos de `Administración y preferencias`: `Gestión de usuarios`, `Gestionar catálogo de UdM`, idioma predeterminado y tiempo de inactividad de sesión. La ventana de balance está en el informe de Balance.",
                "`Gestión de usuarios` abre usuarios, solicitudes de acceso y asignación de roles. Cuando hay solicitudes en espera, ese mosaico (y el de `Gestión de usuarios` en la consola) muestra un conteo (hasta `99+`). El mismo conteo aparece en `Consola de admin` en la barra lateral.",
                "Tus propias asignaciones de rol están en `Mi cuenta → Tu acceso`, no en esta consola.",
              ],
            },
          ],
        },
        {
          id: "user-management",
          access: MODULE_ACCESS.adminConsole,
          title: "Gestión de usuarios",
          blocks: [
            {
              kind: "list",
              items: [
                "`Gestionar usuarios` crea y actualiza personas en esta organización.",
                "`Solicitudes de acceso` aprueba o rechaza pedidos de unión con un rol de sitio.",
                "`Gestionar asignación de roles` asigna roles de sitio o admin de la organización.",
                "`Tokens de acceso a la API` lista cada token personal de la organización para que puedas revocar uno. Cada persona crea el suyo desde `Mi cuenta` cuando un rol incluye ese permiso.",
              ],
            },
          ],
        },
        {
          id: "api-tokens",
          access: MODULE_ACCESS.adminConsole,
          title: "Tokens de acceso a la API",
          blocks: [
            {
              kind: "p",
              text: "Abre `Consola de admin → Gestión de usuarios → Tokens de acceso a la API`. La tabla lista cada token personal de la organización: titular, nombre, prefijo, creado, vence, último uso y estado. `Revocar` rechaza la siguiente solicitud que presente ese token. Desde aquí no se crea un token para otra persona.",
            },
          ],
        },
        {
          id: "settings",
          access: MODULE_ACCESS.adminConsole,
          title: "Preferencias y módulos de la bancada",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Idioma predeterminado", required: true, text: "Idioma para quien aún no eligió uno. Cualquiera puede cambiarlo en la barra lateral. Este control está en `Administración y preferencias`." },
                { name: "Permitir solicitudes de acceso", required: false, text: "Ábrelo desde el mosaico de `Módulos`. Encendido: tras iniciar sesión en Cognito (contraseña, Google o GitHub), alguien puede pedir unirse con el código exacto en `Elige una organización` — también usuarios nuevos sin membresía. Tú decides en Solicitudes de acceso. Apagado: quien solicita recibe la misma respuesta genérica y la página no confirma si el código existe. Esta opción no abre Cognito a desconocidos; la invitación o política de federación de Cognito sigue controlando quién puede autenticarse." },
                { name: "Jerarquía corral / tolva", required: false, text: "Apagado por defecto. Apagado: al crear un galpón se crea almacenamiento por defecto y se muestra sitio → galpón. Encendido: gestionas corrales y tolvas manualmente." },
                { name: "Consumir por FEFO", required: false, text: "Encendido por defecto. Encendido: los lotes se eligen solos (vencimiento más próximo, luego recepción más antigua; los lotes sin vencimiento al final). Apagado: cada línea de consumo debe elegir su lote." },
                { name: "Compras", required: false, text: "Solicitudes, órdenes y recibir en sitio tienen cada uno su interruptor en el mosaico de Compras. Apagar oculta esa parte y rechaza sus llamadas API. Compras sigue en la navegación mientras quede al menos una parte activa. Se conservan solicitudes y órdenes históricas." },
                { name: "Consumir / Transferencias / Correcciones de libro / Reposición / Cumplimiento / Planta de alimento", required: false, text: "Encendidos por defecto. Apagar oculta el módulo a todos y rechaza sus llamadas API. Los datos históricos se conservan. Consumir por FEFO sigue siendo un control aparte y solo cambia cómo se eligen los lotes." },
                { name: "Ventana de balance", required: false, text: "Periodo de alerta, ventana móvil, regla y ancho de banda. Se definen en el encabezado del informe de Balance. `Guardar mi panel` conserva esa configuración para quien inició sesión, en este navegador. Las alertas de la tabla conservan la ventana de la organización." },
                { name: "Conteos de inventario", required: false, text: "Tolerancia de variación, umbral de aprobador distinto y días de obsolescencia para las APIs de conteo. Ábrelo desde su mosaico en `Módulos`." },
              ],
            },
            { kind: "p", text: "Haz clic en un mosaico de módulo para abrir su configuración. Los interruptores se guardan al instante (`Configuración guardada.`). La política de conteo usa su botón Guardar. Cada persona guarda su propio panel desde el informe de Balance." },
            { kind: "note", tone: "warn", text: "Apagar un módulo también oculta su guía en este manual." },
          ],
        },
        {
          id: "insights",
          access: MODULE_ACCESS.adminConsole,
          title: "Ajustes de Análisis",
          blocks: [
            {
              kind: "p",
              text: "Abre `Consola de admin → Configuración de Análisis` (o `Configurar Análisis` desde Análisis). Necesitas `insights.configure`.",
            },
            {
              kind: "fields",
              rows: [
                { name: "Análisis / Mostrar dinero", required: false, text: "Interruptores de la organización para el área de Análisis y las columnas de dinero." },
                { name: "Rango / intervalo / rango máximo", required: false, text: "Rango predeterminado en días, intervalo y el rango más largo que puede cubrir una lectura." },
                { name: "Base mínima para la tasa de desperdicio", required: false, text: "Oculta la tasa cuando la base de costo está por debajo de este monto." },
              ],
            },
            { kind: "note", tone: "note", text: "Cada guardado muestra qué cambiará. Los cambios concurrentes devuelven `STALE_VERSION`: recarga e inténtalo de nuevo." },
          ],
        },
        {
          id: "expiry",
          access: MODULE_ACCESS.adminConsole,
          title: "Exposición a vencimientos",
          blocks: [
            {
              kind: "p",
              text: "Abre `Consola de admin → Cumplimiento → Exposición a vencimientos` con Cumplimiento activo. Necesitas `insights.configure`.",
            },
            {
              kind: "fields",
              rows: [
                { name: "expiry_buckets_days", required: false, text: "De 1 a 5 límites ascendentes, entre 1 y 730 días. Predeterminado `30, 60, 90`. Se puede cambiar por categoría o producto, por ejemplo vacunas en `15, 30, 60`." },
                { name: "expiry_scan_within_days", required: false, text: "Hasta dónde mira la revisión diaria, de 1 a 730. Si lo dejas vacío, la revisión usa el límite más grande." },
                { name: "expiry_include_feed", required: false, text: "Apagado por defecto. Encendido: los lotes de alimento con fecha entran a las ventanas y a la revisión. Los lotes sin fecha se listan de todos modos." },
              ],
            },
            {
              kind: "note",
              tone: "note",
              text: "Con Cumplimiento apagado, esta sección se oculta, `Vencimientos` se oculta y la revisión diaria sigue en 30 días.",
            },
          ],
        },
        {
          id: "insights-scope",
          access: MODULE_ACCESS.adminConsole,
          title: "Alcance de Análisis",
          blocks: [
            {
              kind: "steps",
              items: [
                "Abre Configuración de Análisis → Alcance de Análisis y elige a una persona.",
                "Elige un modo: Desde roles por sitio, Toda la organización (solo administradores) o Restringido.",
                "En Restringido, agrega reglas por tipo y valor, revisa la vista previa y guarda.",
              ],
            },
            {
              kind: "note",
              tone: "warn",
              text: "No puedes otorgar un alcance más amplio que el tuyo. Los rechazos devuelven `INSIGHTS_SCOPE_FORBIDDEN`.",
            },
          ],
        },
        {
          id: "balance-window",
          access: MODULE_ACCESS.insights,
          title: "Ventana de balance",
          blocks: [
            {
              kind: "p",
              text: "Los valores de la organización y las excepciones están en `Admin → Configuración de Análisis → Ventana de balance`. Tu ventana personal del gráfico sigue guardándose desde el encabezado del informe de Balance (`Guardar mi panel`).",
            },
            {
              kind: "fields",
              rows: [
                { name: "Periodo", required: true, text: "`Semanal (semanas ISO)` o `Mensual` (valor de la organización)." },
                { name: "Ventana móvil (periodos)", required: true, text: "Cuántos periodos cerrados alimentan el promedio, 1–24." },
                { name: "Regla / ancho de banda", required: true, text: "`± porcentaje` o `± desviaciones estándar`, y el ancho." },
                { name: "Medidas con alerta", required: false, text: "ordenado, recibido, consumido — apaga una para dejar de alertar sin ocultar la cifra." },
                { name: "Excepciones", required: false, text: "Agrega una excepción por sitio, categoría o producto. Las alertas muestran `fijado para …`. Revocar vuelve al nivel de arriba." },
              ],
            },
          ],
        },
        {
          id: "thresholds",
          access: MODULE_ACCESS.adminConsole,
          title: "Umbrales",
          blocks: [
            {
              kind: "p",
              text: "Umbrales de cobertura, desperdicio, precio y proveedores en Configuración de Análisis. Cobertura, meta de desperdicio, tolerancia de precio y tolerancia de lead time se pueden excepcionar por sitio, categoría o producto.",
            },
            {
              kind: "note",
              tone: "tip",
              text: "Quien no puede configurar puede probar valores con Escenario en Análisis → Stock. Los escenarios no se guardan para otros hasta Guardar como predeterminado (solo quien configura).",
            },
          ],
        },
        {
          id: "kpi-catalog",
          access: MODULE_ACCESS.adminConsole,
          title: "Tarjetas en Análisis y en el Panel",
          blocks: [
            {
              kind: "steps",
              items: [
                "Abre Configuración de Análisis → Tarjetas.",
                "Escribe de 3 a 6 códigos de tarjeta para Análisis y para el Panel, en orden (separados por comas).",
                "Guarda. Apagar una tarjeta la oculta; no borra el historial.",
              ],
            },
          ],
        },
        {
          id: "landing",
          access: MODULE_ACCESS.adminConsole,
          title: "Página de inicio por rol",
          blocks: [
            {
              kind: "p",
              text: 'Mapa JSON de rol a `/` o `/insights`. Ejemplo: `{"director":"/insights"}`. Si esa página está apagada o la persona no tiene acceso, llega al Panel.',
            },
          ],
        },
        {
          id: "audit",
          access: MODULE_ACCESS.adminConsole,
          title: "Historial de cambios",
          blocks: [
            {
              kind: "list",
              items: [
                "Cada cambio de ajustes, excepciones y alcance se lista con persona, hora y valores antes/después.",
                "Guardar con valores desactualizados muestra `STALE_VERSION`. Recarga y aplica tu cambio de nuevo.",
              ],
            },
          ],
        },
        {
          id: "users",
          access: MODULE_ACCESS.adminConsole,
          title: "Usuarios",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Correo", required: true, text: "Único en la organización, sin distinguir mayúsculas. Debe coincidir con su correo de Cognito, Google o GitHub." },
                { name: "Etiqueta de admin", required: true, text: "Cómo reconoces a la persona en el directorio (1–255 caracteres). No es el nombre de perfil que verá. En `Actualizar usuario` ya viene la etiqueta actual." },
                { name: "Contraseña", required: false, text: "Déjala vacía cuando el acceso es por Cognito (invitación por contraseña, Google o GitHub). Si la defines, mínimo 8 caracteres. Se usa en hosts de LAN y desarrollo." },
                { name: "Nueva contraseña (opcional)", required: false, text: "En `Actualizar usuario`: déjala vacía para mantener la contraseña actual." },
              ],
            },
            { kind: "p", text: "`Invitar usuario` añade la cuenta. El nombre de perfil se toma de Cognito en el primer inicio de sesión; hasta entonces el directorio muestra `Nombre de perfil pendiente (se toma de Cognito en el primer inicio de sesión).` Un usuario nuevo no tiene acceso hasta que le asignes un rol en Asignación de roles, o apruebes una solicitud de acceso." },
            {
              kind: "list",
              items: [
                "Cada fila del directorio tiene acciones con icono: lápiz (`Editar`), reloj (`Actividad`) y un interruptor Activo/Inactivo (`Desactivar`).",
                "El lápiz abre en esa fila el formulario de etiqueta de admin / contraseña opcional (ya no hay un panel de actualización separado debajo de la lista).",
                "Apagar el interruptor Activo retira la membresía sin borrado duro: la persona pierde el acceso a esta organización; el historial y las concesiones quedan registrados. No puedes desactivarte a ti mismo ni al último administrador de la organización. No hay reactivación en la aplicación — el interruptor queda apagado si ya está inactivo.",
                "El reloj abre una línea de tiempo compuesta de membresía, concesiones de rol, identidades vinculadas y acciones de ese usuario (libro, transferencias, conteos y similares). No hay una tabla de actividad aparte. Filtra por Acceso / Operaciones / Cumplimiento o un rango Desde–Hasta; un resultado vacío con filtros significa que nada coincidió, no que falte el usuario.",
              ],
            },
          ],
        },
        {
          id: "access-requests",
          access: MODULE_ACCESS.adminConsole,
          title: "Solicitudes de acceso",
          blocks: [
            {
              kind: "p",
              text: "Quienes ya iniciaron sesión pueden pedir unirse desde `Elige una organización`. Las solicitudes pendientes están en `/admin/access-requests`. Solo un administrador de la organización puede abrirla.",
            },
            {
              kind: "p",
              text: "Cada fila muestra el correo de quien solicita, cómo inició sesión, una identidad abreviada y su mensaje si escribió uno. Elige una fila para resolverla. Una lista vacía dice `No hay solicitudes pendientes.`",
            },
            {
              kind: "fields",
              rows: [
                { name: "Etiqueta de admin", required: false, text: "Etiqueta de directorio. No es el nombre de perfil." },
                { name: "Rol para el solicitante", required: true, text: "Rol de sitio que se otorga al aprobar: `Gestor de inventario`, `Aprobador`, `Veterinario`, `Solicitudes de compra`, `Órdenes de compra` o `Recepción en sitio`. El admin de la organización (`tenant_admin`) no se puede otorgar aquí." },
                { name: "Sitio del rol", required: true, text: "Granja donde aplica ese rol. La lista empieza en el primer sitio." },
                { name: "Nota (opcional)", required: false, text: "Nota de auditoría de la decisión, hasta 500 caracteres." },
              ],
            },
            {
              kind: "list",
              items: [
                "`Aprobar` otorga ese único rol en ese sitio y muestra `Solicitud aprobada.`",
                "`Rechazar` no otorga nada y muestra `Solicitud rechazada.`",
              ],
            },
            {
              kind: "note",
              tone: "warn",
              text: "Para convertir a alguien en administrador de la organización, aprueba aquí un rol de sitio y luego asigna `tenant_admin` en Asignación de roles.",
            },
          ],
        },
        {
          id: "grants",
          access: MODULE_ACCESS.adminGrants,
          title: "Asignación de roles",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Id de usuario", required: true, text: "Los administradores eligen del directorio (`etiqueta de admin — correo`); los gestores de inventario pegan el UUID del usuario." },
                { name: "Código de rol", required: true, text: "Un rol integrado (inventory_manager, approver, veterinarian, procurement_requests, procurement_orders, procurement_receive), un rol personalizado o tenant_admin." },
                { name: "Sitio", required: true, text: "Granja donde aplica el rol. tenant_admin abarca toda la organización, pero igual se registra con un sitio." },
              ],
            },
            { kind: "p", text: "Haz clic en `Asignar concesión`. Las asignaciones se verifican en vivo; el usuario ve los nuevos módulos al recargar la página." },
            { kind: "p", text: "`Tus roles`, arriba, lista tus propias asignaciones." },
          ],
        },
        {
          id: "custom-roles",
          access: MODULE_ACCESS.adminConsole,
          title: "Roles personalizados",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Código de rol", required: true, text: "Minúsculas, dígitos y guiones bajos, empezando con letra, p. ej. `jefe_galpon`." },
                { name: "Nombre del rol", required: true, text: "Nombre legible." },
                { name: "Permisos", required: false, text: "Marca cada capacidad que agrupa el rol (Ubicaciones, Catálogo, Consumo, Solicitudes de compra, etc.)." },
              ],
            },
            { kind: "p", text: "Haz clic en `Crear rol` y luego asígnalo en un sitio como cualquier otro rol." },
          ],
        },
        {
          id: "uom",
          access: MODULE_ACCESS.adminConsole,
          title: "Unidades de medida",
          blocks: [
            {
              kind: "list",
              items: [
                "`Cargar tipos/unidades estándar` agrega un conjunto estándar de tipos y unidades con un clic — un buen primer paso.",
                "`Crear tipo de unidad`: código de tipo (p. ej. `dose`) y nombre.",
                "`Crear unidad`: tipo, código de unidad (p. ej. `doses`) y nombre.",
                "`Desactivar` / `Activar` por tipo o unidad. Las unidades inactivas no se usan en trabajo nuevo.",
              ],
            },
            { kind: "note", tone: "warn", text: "Las cantidades deben usar el mismo tipo de unidad que la unidad base del artículo — un artículo en dosis nunca se consume en kg o L." },
          ],
        },
        {
          id: "errors",
          title: "Mensajes y cómo resolverlos",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "Se requiere acceso de admin", meaning: "No tienes `tenant_admin`.", fix: "Pídelo a un administrador existente." },
                { code: "DUPLICATE_USER_EMAIL", meaning: "El correo ya está registrado en la organización.", fix: "Usa otro correo o actualiza el usuario existente." },
                { code: "USER_NOT_FOUND", meaning: "No existe un usuario con ese id.", fix: "Revisa el UUID o elige del directorio." },
                { code: "DUPLICATE_UOM_CODE", meaning: "El código de unidad o tipo ya existe.", fix: "Usa otro código o reactiva el existente." },
                { code: "UOM_TYPE_NOT_FOUND", meaning: "El tipo elegido ya no existe.", fix: "Recarga y elige de nuevo." },
                { code: "VALIDATION_ERROR", meaning: "Un campo no es válido (p. ej. contraseña de menos de 8).", fix: "Corrige el campo e intenta de nuevo." },
                { code: "FORBIDDEN", meaning: "No puedes asignar roles en ese sitio.", fix: "Necesitas `inventory_manager` allí, o `tenant_admin`." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Preguntas frecuentes",
          blocks: [
            { kind: "subheading", text: "Asigné un rol pero el usuario aún no ve el módulo." },
            { kind: "p", text: "Pídele que recargue. Revisa también que el módulo esté encendido y que la asignación sea en el sitio correcto." },
          ],
        },
      ],
      related: ["getting-started", "locations", "catalog", "dashboard"],
      terms: ["tenant-admin", "access-request", "role", "role-grant", "custom-role", "permission", "module-flag", "uom", "uom-type", "balance-window", "pen-bin-hierarchy", "fefo"],
    },
  },

  glossary: {
    tenant: { term: "Organización", definition: "Tu espacio privado en VetPharma Track. Todos los datos, usuarios y la configuración pertenecen a una organización y son invisibles para las demás. El código del rol de su administrador sigue siendo `tenant_admin`.", modules: ["getting-started", "admin"] },
    "tenant-slug": { term: "Código de la organización", definition: "Identificador corto de una organización. Después de iniciar sesión eliges una en `Elige una organización`. Para pedir unirte a otra, escribe este código exacto: la página no busca ni confirma el código.", example: "`agro-norte`", modules: ["getting-started", "admin"] },
    "access-request": { term: "Solicitud de acceso", definition: "Pedido para unirse a una organización, enviado desde `Elige una organización` con el código exacto. Un administrador de la organización la aprueba con un rol de sitio, o la rechaza. Desde esa pantalla no se otorga el admin de la organización.", modules: ["getting-started", "admin"] },
    site: { term: "Sitio", definition: "Una granja. La raíz del árbol de ubicaciones y el límite de las asignaciones de rol. Tiene país y zona horaria.", modules: ["locations", "admin", "procurement"] },
    barn: { term: "Galpón", definition: "Un edificio dentro de un sitio. En modo simple guarda stock mediante su almacenamiento por defecto.", modules: ["locations"] },
    pen: { term: "Corral", definition: "Área de un grupo de animales dentro de un galpón. Solo se usa con la jerarquía corral/tolva activa.", modules: ["locations"] },
    bin: { term: "Tolva", definition: "Punto de almacenamiento donde se rastrea el stock. Puede guardar varios productos a la vez.", modules: ["locations", "consume", "transfers"] },
    "default-storage": { term: "Almacenamiento por defecto", definition: "La tolva creada automáticamente bajo un galpón en modo simple, para que tenga stock sin corrales ni tolvas.", modules: ["locations"] },
    "working-location": { term: "Ubicación de trabajo", definition: "El sitio, galpón y opcionalmente corral y tolva elegidos en el encabezado. Las pantallas la usan como el lugar donde trabajas.", modules: ["getting-started", "dashboard", "consume", "procurement", "replenishment"] },
    "pen-bin-hierarchy": { term: "Jerarquía corral / tolva", definition: "Configuración de la organización que habilita corrales y tolvas manuales. Apagada por defecto.", modules: ["locations", "admin"] },
    role: { term: "Rol", definition: "Conjunto con nombre de permisos, como `inventory_manager` o `approver`.", modules: ["getting-started", "admin"] },
    "role-grant": { term: "Asignación de rol", definition: "Asignación de un rol a un usuario en un sitio. El acceso siempre se verifica con asignaciones en vivo.", modules: ["getting-started", "admin"] },
    permission: { term: "Permiso", definition: "Una capacidad individual, como `stock.consume`. Los roles agrupan permisos.", modules: ["getting-started", "admin"] },
    "custom-role": { term: "Rol personalizado", definition: "Rol definido por la organización con permisos elegidos a mano.", modules: ["admin"] },
    "tenant-admin": { term: "Admin de la organización", definition: "Rol con acceso total a la Consola de admin y a todos los módulos activos de la organización.", modules: ["admin", "getting-started"] },
    "inventory-manager": { term: "Gestor de inventario", definition: "Rol de sitio para el trabajo diario: ubicaciones, catálogo, consumo, compras, transferencias, correcciones, reposición, planta y asignaciones en ese sitio.", modules: ["getting-started"] },
    approver: { term: "Aprobador", definition: "Rol de sitio que decide solicitudes de compra y de reposición.", modules: ["procurement", "replenishment"] },
    veterinarian: { term: "Veterinario", definition: "Rol de sitio que gestiona VFD, grupos animales, evidencia y autorización de retiro.", modules: ["compliance"] },
    "procurement-roles": { term: "Roles aislados de compras", definition: "`procurement_requests`, `procurement_orders` y `procurement_receive`: cada uno habilita exactamente una pestaña de Compras.", modules: ["procurement", "admin"] },
    "reference-product": { term: "Producto de referencia", definition: "Identidad canónica del producto (clase, unidad base, etapa, datos médicos). Los artículos de proveedor se ligan a él.", modules: ["catalog"] },
    "inventory-item": { term: "Artículo de proveedor (artículo de inventario)", definition: "El SKU inventariable y pedible usado en órdenes, recepciones, consumos y stock — incluida la presentación de empaque.", modules: ["catalog", "procurement", "consume"] },
    "item-class": { term: "Clase de artículo", definition: "`supply` (insumo), `feed_ingredient` (ingrediente), `supervised_supply` (insumo supervisado) o `medical_product` (médico). Fija al crear. El insumo supervisado lleva principio activo y puede requerir VFD sin atributos médicos completos.", modules: ["catalog"] },
    supplier: { term: "Proveedor", definition: "Vendedor externo que vende artículos a tu organización.", modules: ["suppliers", "catalog", "procurement", "receipt-intake"] },
    "supplier-sku": { term: "SKU del proveedor", definition: "El código de producto del proveedor, tal como aparece en su factura.", modules: ["catalog"] },
    uom: { term: "Unidad de medida (UdM)", definition: "Unidad de las cantidades, del catálogo de UdM de la organización.", example: "`kg`, `L`, `doses`", modules: ["admin", "catalog", "consume"] },
    "uom-type": { term: "Tipo de unidad", definition: "Familia de unidades, como masa, volumen o dosis. Las cantidades deben quedarse dentro del tipo de la unidad base.", modules: ["admin", "catalog"] },
    "base-uom": { term: "UdM base", definition: "Unidad de inventario del artículo. Toda cantidad del libro para el artículo la usa.", modules: ["catalog"] },
    presentation: { term: "Presentación", definition: "Tamaño del empaque según la etiqueta de un artículo de proveedor (SKU).", example: "`100 ML`", modules: ["catalog"] },
    "stage-applicability": { term: "Aplicabilidad por etapa", definition: "Etapa productiva a la que aplica: ambos, ceba o cría.", modules: ["catalog"] },
    characteristics: { term: "Características", definition: "Descripción opcional en texto libre de un producto de referencia (composición, forma, rasgos).", modules: ["catalog"] },
    "how-to-apply": { term: "Modo de uso", definition: "Instrucciones opcionales de aplicación o uso en un producto de referencia.", modules: ["catalog"] },
    warnings: { term: "Advertencias", definition: "Precauciones opcionales de seguridad o manejo en un producto de referencia.", modules: ["catalog"] },
    "active-ingredient": { term: "Principio activo", definition: "La sustancia activa de un producto médico o insumo supervisado.", modules: ["catalog"] },
    "medical-product": { term: "Producto médico", definition: "Clase para medicamentos y vacunas; lleva datos de VFD, retiro y almacenamiento, y exige vencimiento del lote al recibir.", modules: ["catalog", "compliance"] },
    "storage-condition": { term: "Condición de almacenamiento", definition: "Ambiente, refrigerado o congelado.", modules: ["catalog"] },
    "controlled-schedule": { term: "Programa controlado", definition: "Etiqueta opcional para sustancias controladas.", modules: ["catalog"] },
    "soft-deactivate": { term: "Desactivar (suave)", definition: "Retirar un registro sin borrarlo. Sale de los selectores pero conserva su historial.", modules: ["locations", "catalog", "admin"] },
    ledger: { term: "Libro", definition: "El registro de solo anexado de cada movimiento de stock. Todos los saldos se calculan desde él.", modules: ["getting-started", "ledger"] },
    "ledger-transaction": { term: "Transacción del libro", definition: "Una fila de movimiento con signo: positiva para entradas, negativa para salidas.", modules: ["ledger", "consume"] },
    "movement-type": { term: "Tipo de movimiento", definition: "`receipt`, `consumption`, `waste`, `transfer_in`, `transfer_out` o `adjustment`.", modules: ["ledger"] },
    "stock-on-hand": { term: "Existencia", definition: "Suma de cantidades del libro para un artículo en una ubicación, opcionalmente a una fecha.", modules: ["dashboard"] },
    "bin-contents": { term: "Contenido de tolva", definition: "Todos los productos con existencia positiva en una tolva.", modules: ["dashboard"] },
    lot: { term: "Lote", definition: "Un lote físico rastreable creado al recibir, ligado a su línea de OC. No tiene saldo guardado.", modules: ["procurement", "consume", "transfers"] },
    "lot-code": { term: "Código de lote", definition: "Identificador del lote, normalmente el número de lote del proveedor.", modules: ["procurement"] },
    "expiry-date": { term: "Fecha de vencimiento", definition: "Fecha en que vence un lote. Obligatoria en lotes médicos; alimenta FEFO y alertas de vencimiento.", modules: ["procurement", "consume"] },
    fefo: { term: "FEFO", definition: "Primero en vencer, primero en salir: se usan primero los lotes que vencen antes; si empatan, la recepción más antigua, y los lotes sin vencimiento van al final.", modules: ["consume", "admin"] },
    consumption: { term: "Consumo", definition: "Movimiento negativo del libro que registra el uso desde una tolva.", modules: ["consume"] },
    "purchase-request": { term: "Solicitud de compra", definition: "Pedido de mercancía sin proveedor ni precio, decidido por un aprobador.", modules: ["procurement"] },
    "purchase-order": { term: "Orden de compra (OC)", definition: "Pedido a un proveedor para un sitio destino. Su estado se calcula desde la confirmación y las recepciones.", modules: ["procurement"] },
    "po-line": { term: "Línea de OC", definition: "Una línea con precio de la OC: artículo, cantidad, unidad, costo unitario, moneda.", modules: ["procurement"] },
    "po-receipt": { term: "Recepción de OC", definition: "Una llegada contra una línea de OC, parcial o repetida. Registra el costo real y crea un lote.", modules: ["procurement", "receipt-intake"] },
    "over-receipt": { term: "Sobre-recepción", definition: "Recibir más de lo pedido. Permitida y marcada como `OVER_RECEIVED`.", modules: ["procurement"] },
    "receipt-attachment": { term: "Adjunto de comprobante", definition: "Archivo de factura o comprobante del proveedor adjunto a una OC.", modules: ["procurement"] },
    "supplier-invoice-ref": { term: "Ref. factura proveedor", definition: "Número de factura del documento del proveedor.", example: "`FERI1889419`", modules: ["procurement", "receipt-intake"] },
    "receipt-import": { term: "Ingreso de comprobante", definition: "Un PDF de proveedor guardado con su estado de extracción y revisión. Nunca cambia el stock.", modules: ["receipt-intake"] },
    transfer: { term: "Transferencia", definition: "Mover un lote completo entre tolvas: iniciada, luego completada o cancelada.", modules: ["transfers"] },
    "transfer-legs": { term: "Movimientos de transferencia", definition: "El par de movimientos iguales y opuestos (`transfer_out` y `transfer_in`) escritos al completar una transferencia.", modules: ["transfers"] },
    correction: { term: "Corrección", definition: "Un `adjustment` vinculado que revierte por completo un movimiento anterior.", modules: ["ledger"] },
    "stock-policy": { term: "Política de stock", definition: "Datos de reorden de un artículo en una tolva: demanda diaria promedio, lead time, stock de seguridad.", modules: ["replenishment"] },
    "reorder-point": { term: "Punto de reorden (PR)", definition: "Se calcula como demanda × días de lead time + stock de seguridad. Nunca se escribe.", example: "5/día × 7 días + 10 = 45", modules: ["replenishment"] },
    "average-daily-demand": { term: "Demanda diaria promedio", definition: "Unidades promedio consumidas por día en una tolva.", modules: ["replenishment"] },
    "lead-time": { term: "Lead time", definition: "Días entre pedir y recibir; se permiten fracciones.", modules: ["replenishment"] },
    "safety-stock": { term: "Stock de seguridad", definition: "Colchón para cubrir retrasos y picos de demanda.", modules: ["replenishment"] },
    "replenishment-request": { term: "Solicitud de reposición", definition: "Borrador generado por el sistema cuando el stock llega al punto de reorden. Requiere aprobación humana.", modules: ["replenishment"] },
    dispatch: { term: "Despacho", definition: "Último paso de una solicitud de reposición aprobada, hecho por un gestor de inventario.", modules: ["replenishment"] },
    "optimistic-version": { term: "Versión (v1, v2…)", definition: "Contador en las solicitudes que evita que dos personas sobrescriban la decisión de la otra. Una decisión desactualizada devuelve `STALE_VERSION`.", modules: ["procurement", "replenishment"] },
    vfd: { term: "VFD (Veterinary Feed Directive)", definition: "Autorización legal que une un veterinario, un artículo médico, un grupo animal, una ventana de validez y un límite de dosis. Siempre se elige explícitamente.", modules: ["compliance", "consume", "catalog"] },
    "vfd-version": { term: "Versión de VFD", definition: "Los VFD son inmutables; una modificación es una versión nueva con el mismo código de autorización.", modules: ["compliance"] },
    "vfd-revocation": { term: "Revocación de VFD", definition: "Terminar un VFD desde ahora. Se registra una vez; la ventana de validez no se reescribe.", modules: ["compliance"] },
    "animal-group": { term: "Grupo animal", definition: "Rebaño o lote de un sitio al que aplica un VFD. Los límites de dosis se controlan por grupo.", modules: ["compliance"] },
    "dose-limit": { term: "Límite de dosis", definition: "Dosis total máxima bajo un VFD. Alcanzarla exactamente está permitido.", modules: ["compliance", "consume"] },
    "withdrawal-period": { term: "Periodo de retiro", definition: "Días mínimos tras la última dosis antes de despachar animales (`Días de retiro` del producto).", modules: ["catalog", "compliance"] },
    "withdrawal-clearance": { term: "Autorización de retiro", definition: "Cálculo en vivo de la fecha de liberación: último tratamiento más periodo de retiro, en la zona horaria del sitio.", modules: ["compliance"] },
    "vfd-evidence": { term: "Evidencia VFD", definition: "Reconstrucción histórica de un VFD y cada consumo bajo él.", modules: ["compliance"] },
    ration: { term: "Ración", definition: "Versión inmutable de receta de planta: nombre, versión, etapa objetivo, líneas de ingredientes.", modules: ["feed-mill"] },
    "ration-line": { term: "Línea de ración", definition: "Un ingrediente y su porcentaje de inclusión en una ración. Las líneas suman 100%.", modules: ["feed-mill"] },
    "feed-batch": { term: "Lote de planta", definition: "Registro inmutable de lo que produjo la planta con una versión de ración. No es inventario de granja.", modules: ["feed-mill"] },
    "mill-lot-code": { term: "Código de lote de planta", definition: "Identificador único de un lote de planta.", modules: ["feed-mill"] },
    "balance-report": { term: "Informe de balance", definition: "Tabla y gráfico del Panel con lo pedido, recibido y consumido frente a su promedio móvil.", modules: ["dashboard"] },
    "moving-average-band": { term: "Banda del promedio móvil", definition: "Rango permitido alrededor del promedio de periodos anteriores; salir de él genera una alerta.", modules: ["dashboard", "admin"] },
    "balance-window": { term: "Ventana de balance", definition: "Configuración de la organización para periodos de alerta, largo de ventana, regla y ancho de banda. Se guarda desde el encabezado del informe de Balance.", modules: ["admin", "dashboard"] },
    insights: { term: "Análisis", definition: "Vista de gestión de gasto, valor de existencias, desperdicio, exceso y vencimientos, calculada al abrir la página.", modules: ["insights", "admin"] },
    director: { term: "Director", definition: "Rol que ve Análisis, incluido el dinero, y no puede cambiar datos operativos.", modules: ["insights", "getting-started"] },
    "data-scope": { term: "Alcance", definition: "La parte de la organización que una persona puede ver en Análisis. Los filtros la pueden estrechar y no la pueden ampliar.", modules: ["insights", "admin"] },
    "scope-rule": { term: "Regla de alcance", definition: "Un límite por sitio, galpón, etapa, categoría, producto o proveedor. Las reglas de una misma dimensión se combinan; las de dimensiones distintas se aplican todas.", modules: ["insights", "admin"] },
    "committed-spend": { term: "Gasto comprometido", definition: "Cantidad × precio acordado en líneas de órdenes confirmadas. Las líneas canceladas quedan fuera.", modules: ["insights"] },
    "received-spend": { term: "Gasto recibido", definition: "Cantidad × precio real en recepciones.", modules: ["insights"] },
    "lot-cost": { term: "Costo del lote", definition: "El precio unitario registrado al recibir el lote.", modules: ["insights", "ledger"] },
    "consumed-cost": { term: "Costo consumido", definition: "Cantidad consumida × costo del lote.", modules: ["insights"] },
    "days-of-cover": { term: "Días de cobertura", definition: "Cuántos días duran las existencias al uso diario reciente.", modules: ["insights"] },
    "excess-stock": { term: "Exceso", definition: "Existencias por encima de la cobertura máxima. Su valor es dinero inmovilizado de más.", modules: ["insights"] },
    "waste-rate": { term: "Tasa de desperdicio", definition: "Costo de desperdicio ÷ (costo consumido + costo de desperdicio).", modules: ["insights"] },
    ppv: { term: "Variación de precio", definition: "(Precio pagado − precio acordado) × cantidad recibida, solo en la misma moneda.", modules: ["insights"] },
    "supplier-lead-time": { term: "Tiempo de entrega", definition: "Días desde la confirmación de la orden hasta la primera recepción. Administración lo compara con el tiempo de la política de stock mediante `lead_time_tolerance_pct`.", modules: ["admin", "insights"] },
    "fill-rate": { term: "Cumplimiento", definition: "Recibido ÷ pedido en órdenes confirmadas hace suficiente tiempo. La espera es el ajuste de Administración `fill_rate_grace_days`.", modules: ["admin", "insights"] },
    "expiry-bucket": { term: "Ventana de vencimiento", definition: "Número de días hacia adelante para agrupar existencias por vencer.", modules: ["insights", "compliance"] },
    provenance: { term: "Origen", definition: "De dónde viene un umbral: organización, sitio, categoría, producto o escenario.", modules: ["insights", "admin"] },
    override: { term: "Ajuste específico", definition: "Un umbral para un sitio, categoría o producto que reemplaza ahí el valor de la organización.", modules: ["admin", "insights"] },
    "saved-view": { term: "Vista guardada", definition: "Un conjunto de filtros de Análisis con nombre, guardado para ti. Un administrador puede compartirlo con la organización.", modules: ["insights"] },
    "inventory-count": { term: "Conteo de inventario", definition: "Conteo físico comparado con el stock del libro; las variaciones sobre la tolerancia requieren aprobador. Se maneja en el servidor; aún sin pantalla en la bancada.", modules: ["getting-started"] },
    "idempotency-key": { term: "Clave de envío (idempotencia)", definition: "Clave oculta enviada en cada guardado para que los reintentos nunca escriban dos veces. Reusarla con otros datos devuelve `IDEMPOTENCY_KEY_CONFLICT`.", modules: ["getting-started"] },
    "module-flag": { term: "Interruptor de módulo", definition: "Configuración de la organización que enciende o apaga un módulo opcional para todos.", modules: ["admin", "getting-started"] },
    "global-search": { term: "Búsqueda global", definition: "Búsqueda del encabezado en artículos, transacciones, órdenes y solicitudes de tus ubicaciones concedidas. Atajo `/`.", modules: ["getting-started"] },
    "txn-id": { term: "Id de txn", definition: "Id completo de una transacción del libro, mostrado tras recibir, consumir y transferir. Sirve para encontrar o corregir un movimiento.", modules: ["ledger", "consume", "transfers"] },
    uuid: { term: "UUID", definition: "Identificador único de 36 caracteres. Las listas muestran los primeros 8.", example: "`3f2a9c1e-…`", modules: ["getting-started", "transfers", "ledger"] },
  },
};
