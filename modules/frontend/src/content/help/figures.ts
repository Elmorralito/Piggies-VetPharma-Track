import type { Locale } from "@/i18n/locales";
import type { HelpSlug } from "@/lib/modules";

export type ManualFigure = {
  /** Desktop/tablet capture (1440x900), shown from the `lg` breakpoint up. */
  src: string;
  /** Phone-width capture (390x844) of the same screen, shown below `lg`. */
  mobileSrc: string;
  alt: string;
  caption: string;
};

type Copy = { alt: string; caption: string };

const SHOTS = {
  login: {
    src: "/manual/login.jpg",
    mobileSrc: "/manual/login-mobile.jpg",
    en: {
      alt: "Sign-in page asking for a work email, with a language menu",
      caption:
        "Sign-in starts with your work `Email`; `Continue` asks for your `Password` next. Where your host allows it, `Continue with Google` and `Continue with GitHub` appear on this first step. You choose the organization after signing in. The language menu on this page applies before you enter.",
    },
    es: {
      alt: "Página de inicio de sesión que pide el correo de trabajo, con menú de idioma",
      caption:
        "Inicio de sesión (la imagen está en inglés). Empieza con tu `Correo` de trabajo; `Continuar` pide luego tu `Contraseña`. Donde tu host lo permite, en este primer paso aparecen `Continuar con Google` y `Continuar con GitHub`. La organización se elige después de entrar. El menú de idioma de esta página aplica antes de entrar.",
    },
  },
  dashboard: {
    src: "/manual/dashboard.jpg",
    mobileSrc: "/manual/dashboard-mobile.jpg",
    en: {
      alt: "Dashboard with the balance chart and working stock for Barn 2",
      caption:
        "The workbench. The sidebar lists the modules you can open (on narrow screens, the round button in a corner opens the same list). The header is the working location, search, and scope. Balance compares orders, receipts, and consumption with the moving-average band. Working stock is what is on hand at that location.",
    },
    es: {
      alt: "Panel con el gráfico de balance y el stock de trabajo del galpón 2",
      caption:
        "La bancada (imagen en inglés). La barra lateral lista los módulos que puedes abrir (en pantallas angostas, el botón redondo en una esquina abre la misma lista). El encabezado es la ubicación de trabajo, la búsqueda y el alcance. El balance compara pedidos, recepciones y consumo con la banda del promedio móvil. El stock de trabajo es lo que hay en esa ubicación.",
    },
  },
  locations: {
    src: "/manual/locations.jpg",
    mobileSrc: "/manual/locations-mobile.jpg",
    en: {
      alt: "Locations page with create-site and create-barn forms and the current tree",
      caption:
        "Locations builds the farm. Create a site, then a barn under it. The current tree is the result. While the pen/bin hierarchy is off, each barn receives storage on its own.",
    },
    es: {
      alt: "Página de ubicaciones con formularios de sitio y galpón y el árbol actual",
      caption:
        "Ubicaciones arma la granja. Creas un sitio y luego un galpón. El árbol actual es el resultado. Con la jerarquía corral/tolva apagada, cada galpón recibe su almacenamiento automáticamente.",
    },
  },
  catalog: {
    src: "/manual/catalog.jpg",
    mobileSrc: "/manual/catalog-mobile.jpg",
    en: {
      alt: "Catalog page with the supplier form and the reference-product form",
      caption:
        "Catalog starts with a supplier and a reference product: class and base unit. Supplier items, the stockable SKUs, are registered further down this page.",
    },
    es: {
      alt: "Página de catálogo con el formulario de proveedor y el de producto de referencia",
      caption:
        "El catálogo empieza por un proveedor y un producto de referencia: clase y unidad base. Los artículos del proveedor, los SKU que se almacenan, se registran más abajo en esta página.",
    },
  },
  consume: {
    src: "/manual/consume.jpg",
    mobileSrc: "/manual/consume-mobile.jpg",
    en: {
      alt: "Consume by FEFO form with one line for item, quantity, and unit",
      caption:
        "Consume records usage from the working location. With FEFO on, a line names the product, quantity, and unit; the lot is chosen for you. A medical line also needs an explicit VFD.",
    },
    es: {
      alt: "Formulario de consumo por FEFO con una línea de artículo, cantidad y unidad",
      caption:
        "Consumir registra el uso desde la ubicación de trabajo. Con FEFO activo, la línea nombra el producto, la cantidad y la unidad; el lote se elige solo. Una línea médica además necesita un VFD explícito.",
    },
  },
  procurement: {
    src: "/manual/procurement.jpg",
    mobileSrc: "/manual/procurement-mobile.jpg",
    en: {
      alt: "Procurement Orders tab with the create-purchase-order form",
      caption:
        "Procurement, on the Orders tab. A purchase order names the supplier, the farm from the header, the PO number, and one line: item, quantity, unit, and cost. Requests and Receive at site are the other tabs.",
    },
    es: {
      alt: "Pestaña Órdenes de compras con el formulario de crear orden de compra",
      caption:
        "Compras, en la pestaña de órdenes. Una orden nombra el proveedor, la granja del encabezado, el número de OC y una línea: artículo, cantidad, unidad y costo. Solicitudes y Recibir en sitio son las otras pestañas.",
    },
  },
  "receipt-intake": {
    src: "/manual/receipt-intake.jpg",
    mobileSrc: "/manual/receipt-intake-mobile.jpg",
    en: {
      alt: "Receipt intake form for supplier, site, barn, and a supplier PDF",
      caption:
        "Receipt intake keeps the supplier PDF. Choose the supplier, site, and barn, then `Keep PDF`. This screen does not add stock.",
    },
    es: {
      alt: "Formulario de ingreso de comprobante: proveedor, sitio, galpón y PDF",
      caption:
        "El ingreso de comprobante guarda el PDF del proveedor. Elige proveedor, sitio y galpón, y luego `Conservar PDF`. Esta pantalla no suma stock.",
    },
  },
  transfers: {
    src: "/manual/transfers.jpg",
    mobileSrc: "/manual/transfers-mobile.jpg",
    en: {
      alt: "Transfers form and an initiated transfer with Complete and Cancel",
      caption:
        "Transfers moves a lot. Name the item, lot, source bin, destination bin, quantity, and unit, then `Initiate`. An initiated transfer can be completed or cancelled.",
    },
    es: {
      alt: "Formulario de transferencias y una transferencia iniciada con Completar y Cancelar",
      caption:
        "Transferencias mueve un lote. Indica artículo, lote, tolva de origen, tolva de destino, cantidad y unidad, y luego inicia. Una transferencia iniciada se puede completar o cancelar.",
    },
  },
  ledger: {
    src: "/manual/ledger.jpg",
    mobileSrc: "/manual/ledger-mobile.jpg",
    en: {
      alt: "Ledger corrections search and the post-linked-correction button",
      caption:
        "Ledger corrections finds an original movement and posts a linked reversal. The original row stays. Search by product, person, or movement type, or paste the transaction id.",
    },
    es: {
      alt: "Búsqueda de correcciones de libro y el botón de publicar corrección vinculada",
      caption:
        "Correcciones de libro encuentra un movimiento original y publica una reversa vinculada. La fila original permanece. Busca por producto, persona o tipo de movimiento, o pega el id de la transacción.",
    },
  },
  replenishment: {
    src: "/manual/replenishment.jpg",
    mobileSrc: "/manual/replenishment-mobile.jpg",
    en: {
      alt: "Replenishment policy form, an active policy, and a draft request to approve",
      caption:
        "Replenishment sets a stock policy: demand, lead time, and safety stock. The reorder point is calculated. `Evaluate policies` raises a draft; a person approves or rejects it. Nothing is ordered automatically.",
    },
    es: {
      alt: "Formulario de política de reposición, una política activa y un borrador para aprobar",
      caption:
        "Reposición define una política de stock: demanda, días de lead time y stock de seguridad. El punto de reorden se calcula. Evaluar políticas crea un borrador; una persona lo aprueba o lo rechaza. Nada se ordena solo.",
    },
  },
  compliance: {
    src: "/manual/compliance.jpg",
    mobileSrc: "/manual/compliance-mobile.jpg",
    en: {
      alt: "Compliance forms to create an animal group and issue a VFD",
      caption:
        "Compliance registers an animal group and issues a VFD: authorization code, medical item, group, dose limit, and validity window. An issued VFD can be revoked. Consumption never picks a VFD for you.",
    },
    es: {
      alt: "Formularios de cumplimiento para crear un grupo animal y emitir un VFD",
      caption:
        "Cumplimiento registra un grupo animal y emite un VFD: código de autorización, artículo médico, grupo, límite de dosis y vigencia. Un VFD emitido se puede revocar. El consumo nunca elige un VFD por ti.",
    },
  },
  "feed-mill": {
    src: "/manual/feed-mill.jpg",
    mobileSrc: "/manual/feed-mill-mobile.jpg",
    en: {
      alt: "Feed mill forms to create a ration version and record a mill batch",
      caption:
        "Feed mill saves a ration version (name, stage, ingredient, inclusion) and a mill batch against that ration. The note on the screen is the rule: a batch is not barn stock until a later receipt or transfer.",
    },
    es: {
      alt: "Formularios de planta de alimento para crear una ración y registrar un lote",
      caption:
        "La planta de alimento guarda una versión de ración (nombre, etapa, ingrediente, inclusión) y un lote de planta contra esa ración. La nota de la pantalla es la regla: un lote no es stock del galpón hasta una recepción o transferencia posterior.",
    },
  },
  admin: {
    src: "/manual/admin.jpg",
    mobileSrc: "/manual/admin-mobile.jpg",
    en: {
      alt: "Admin console with access summary, management tiles, and default language",
      caption:
        "The admin console shows who is signed in and each role grant they hold. The tiles open `Manage users`, `Access requests`, `Manage UoM catalog`, and `Manage role grants`. Preferences sets the default language for people who have not chosen one.",
    },
    es: {
      alt: "Consola de admin con el resumen de acceso, mosaicos de gestión y el idioma predeterminado",
      caption:
        "La consola de admin muestra quién inició sesión y cada asignación de rol que tiene. Los mosaicos abren `Gestionar usuarios`, `Solicitudes de acceso`, `Gestionar catálogo de UdM` y `Gestionar asignación de roles`. Preferencias fija el idioma predeterminado de quien aún no eligió uno.",
    },
  },
  "access-requests": {
    src: "/manual/access-requests.jpg",
    mobileSrc: "/manual/access-requests-mobile.jpg",
    en: {
      alt: "Access requests page listing two pending requests",
      caption:
        "Access requests lists people who asked to join from the sign-in page. Select one, choose the role and site to grant, then approve or reject. The count of pending requests also shows on the `Admin console` link and its tile.",
    },
    es: {
      alt: "Página de solicitudes de acceso con dos solicitudes pendientes",
      caption:
        "Solicitudes de acceso (la imagen está en inglés) lista a quienes pidieron unirse desde el inicio de sesión. Elige una, el rol y el sitio que vas a otorgar, y luego aprueba o rechaza. La cantidad pendiente también aparece en el enlace `Consola de admin` y en su mosaico.",
    },
  },
} as const satisfies Record<string, { src: string; mobileSrc: string; en: Copy; es: Copy }>;

function pick(shot: (typeof SHOTS)[keyof typeof SHOTS], locale: Locale): ManualFigure {
  const copy = locale === "es_LATAM" ? shot.es : shot.en;
  return { src: shot.src, mobileSrc: shot.mobileSrc, alt: copy.alt, caption: copy.caption };
}

/** Pictures shown under the guide title. Getting started leads with sign-in, then the workbench. */
export function guideFigures(locale: Locale, slug: HelpSlug): ManualFigure[] {
  if (slug === "getting-started") return [pick(SHOTS.login, locale), pick(SHOTS.dashboard, locale)];
  if (slug === "admin") return [pick(SHOTS.admin, locale), pick(SHOTS["access-requests"], locale)];
  const shot = SHOTS[slug as keyof typeof SHOTS];
  return shot ? [pick(shot, locale)] : [];
}

/** Thumbnail on the manual index. Getting started uses the workbench, not the sign-in form. */
export function cardFigure(locale: Locale, slug: HelpSlug): ManualFigure | null {
  if (slug === "getting-started") return pick(SHOTS.dashboard, locale);
  return guideFigures(locale, slug)[0] ?? null;
}
