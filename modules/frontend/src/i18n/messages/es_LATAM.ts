import type { MessageCatalog } from "./en_US";
import { common_es } from "./common";

export const es_LATAM: MessageCatalog = {
  common: { ...common_es },

  brand: "VetPharma Track",
  brandEyebrow: "AgroRB",
  workbenchTitle: "Bancada de trabajo",
  loadingWorkbench: "Cargando bancada…",
  signOut: "Cerrar sesión",
  language: "Idioma",
  locationTree: "Sitio → galpón → corral → tolva",
  locationTreeSimple: "Sitio → galpón",
  locationPicker: "Ubicación de trabajo",
  locationPickerNone: "Sin almacenamiento seleccionado",
  locationPickerExpand: "Cambiar",
  locationPickerCollapse: "Listo",
  locationPickerSite: "Sitio",
  locationPickerBarn: "Galpón",
  locationPickerPen: "Corral",
  locationPickerBin: "Tolva",
  locationPickerNoStorage: "sin almacenamiento",
  locationPickerSimpleHint:
    "Elige un galpón para fijar el almacenamiento de trabajo de esta sesión.",
  locationPickerAdvancedHint:
    "Elige un galpón para usar su almacenamiento por defecto, o un corral/tolva para más detalle.",
  noLocations: "Aún no hay ubicaciones.",
  createSite: "Crear un sitio",

  nav: {
    siteHome: "Inicio del sitio",
    locations: "Ubicaciones",
    catalog: "Catálogo",
    consume: "Consumir por FEFO",
    procurement: "Compras",
    transfers: "Transferencias",
    counts: "Conteos",
    ledger: "Correcciones de libro",
    replenishment: "Reposición",
    compliance: "Cumplimiento",
    feedMill: "Planta de alimento",
    adminConsole: "Consola de admin",
    users: "Usuarios",
    uomCatalog: "Catálogo UdM",
    roleGrants: "Asignación de roles",
  },

  login: {
    title: "Iniciar sesión",
    subtitle:
      "El slug del inquilino delimita tu correo. La sesión queda en una cookie httpOnly.",
    tagline:
      "Control trazable de alimento, medicamentos e insumos desde ingreso de cerdas hasta carga. El stock sale del libro — nunca de un saldo mutable.",
    tenantSlug: "Slug del inquilino",
    email: "Correo",
    password: "Contraseña",
    submit: "Iniciar sesión",
    submitting: "Iniciando sesión…",
    tenantSlugHelp:
      "Identificador corto del inquilino que te dio tu administrador. Delimita el inicio de sesión a la organización correcta.",
    emailHelp: "Correo laboral registrado en este inquilino.",
    passwordHelp:
      "Contraseña de tu cuenta. Tras iniciar sesión la sesión queda en una cookie httpOnly.",
  },

  admin: {
    consoleTitle: "Consola de admin del inquilino",
    consoleSubtitle:
      "Administra el acceso de este inquilino. La autorización siempre recarga concesiones en vivo — no reclamaciones JWT.",
    accessDeniedTitle: "Se requiere acceso de admin",
    accessDeniedGuidance:
      "Esta consola es solo para usuarios con el rol tenant_admin. Pide a un administrador existente que te otorgue acceso.",
    yourGrants: "Tus concesiones en vivo",
    aclTitle: "Modelo de control de acceso",
    aclBody:
      "Los roles de sitio (approver, inventory_manager, veterinarian) autorizan acciones en un sitio. tenant_admin es a nivel de inquilino: habilita la consola de admin, la gestión de usuarios y todas las funciones de la bancada dentro del inquilino.",
    openGrants: "Gestionar asignación de roles",
    openUsers: "Gestionar usuarios",
    openUom: "Gestionar catálogo de UdM",
    backToConsole: "Volver a la consola de admin",
    uomTitle: "Unidades de medida",
    uomSubtitle:
      "Define tipos y unidades para este inquilino. Las cantidades de producto deben usar el mismo tipo que la UdM base del artículo.",
    uomSameTypeRule:
      "Regla: si la UdM base del artículo es del tipo “dose”, la UoM de cantidad debe ser del mismo tipo (p. ej. dose / doses) — nunca kg o L.",
    uomSeedDefaults: "Cargar tipos/unidades estándar",
    uomSeeded: "Catálogo UdM estándar cargado.",
    uomCreateType: "Crear tipo de unidad",
    uomCreateUnit: "Crear unidad",
    uomTypeCreated: "Tipo de unidad creado.",
    uomUnitCreated: "Unidad creada.",
    uomTypesHeading: "Tipos",
    uomUnitsHeading: "Unidades",
    uomTypeCode: "Código de tipo (p. ej. dose)",
    uomTypeName: "Nombre del tipo",
    uomUnitCode: "Código de unidad (p. ej. doses)",
    uomUnitName: "Nombre de unidad",
    uomSelectType: "Seleccionar tipo",
    uomActivate: "Activar",
    usersTitle: "Usuarios",
    usersSubtitle:
      "Crea y actualiza usuarios de este inquilino. Asigna roles en la pantalla de concesiones.",
    createUser: "Crear usuario",
    updateUser: "Actualizar usuario",
    email: "Correo",
    displayName: "Nombre para mostrar",
    password: "Contraseña",
    newPassword: "Nueva contraseña (opcional)",
    userCreated: "Usuario creado.",
    userUpdated: "Usuario actualizado.",
    noUsers: "Aún no hay usuarios.",
    grantsTitle: "Asignación de roles",
    grantsSubtitle:
      "Asigna roles de sitio o tenant_admin (solo admin). Los códigos de rol mostrados no son autoritativos.",
    userId: "Id de usuario",
    roleCode: "Código de rol",
    site: "Sitio",
    assign: "Asignar concesión",
    assignSuccess:
      "Concesión asignada. La autorización siempre recarga concesiones en vivo — no reclamaciones JWT.",
    settingsTitle: "Configuración del inquilino",
    penBinToggle: "Habilitar jerarquía corral / tolva",
    penBinToggleHelp:
      "Desactivado por defecto. Sin esto, al crear un galpón se crea almacenamiento por defecto y la UI solo muestra sitio → galpón. Actívalo para gestionar corrales y tolvas manualmente.",
    complianceModuleToggle: "Habilitar módulo de Cumplimiento",
    complianceModuleToggleHelp:
      "Activado por defecto. Si se desactiva, Cumplimiento se oculta de la bancada y las llamadas API relacionadas se rechazan. Se conservan los datos históricos de VFD.",
    replenishmentModuleToggle: "Habilitar módulo de Reposición",
    replenishmentModuleToggleHelp:
      "Activado por defecto. Si se desactiva, Reposición se oculta de la bancada y las llamadas API relacionadas se rechazan. Se conservan las solicitudes históricas.",
    transfersModuleToggle: "Habilitar módulo de Transferencias",
    transfersModuleToggleHelp:
      "Activado por defecto. Si se desactiva, Transferencias se oculta de la bancada y las llamadas API relacionadas se rechazan. Se conservan las transferencias históricas.",
    ledgerModuleToggle: "Habilitar módulo de Correcciones de libro",
    ledgerModuleToggleHelp:
      "Activado por defecto. Si se desactiva, Correcciones de libro se oculta de la bancada y las llamadas API relacionadas se rechazan. Se conservan las filas históricas del libro.",
    feedMillModuleToggle: "Habilitar módulo de Planta de alimento",
    feedMillModuleToggleHelp:
      "Activado por defecto. Si se desactiva, Planta de alimento se oculta de la bancada y las llamadas API relacionadas se rechazan. Se conservan raciones y lotes históricos.",
    countPolicyTitle: "Política de conteos",
    countPolicyHelp:
      "Ajustes suaves para conteos físicos. Los valores por defecto mantienen el envío único con autoaprobación.",
    countToleranceLabel: "Tolerancia de variación",
    countToleranceHelp:
      "Si |contado − esperado| es menor o igual a este valor, completar no ajusta el libro y las excepciones ocultan el desvío.",
    countApproverThresholdLabel: "Umbral de aprobador distinto",
    countApproverThresholdHelp:
      "Si |variación| supera este valor, el ajuste requiere un aprobador distinto del contador. Vacío = autoaprobación para cualquier tamaño.",
    countApproverThresholdClear: "Quitar umbral (permitir autoaprobación)",
    countStaleDaysLabel: "Ventana de ciclo (días)",
    countStaleDaysHelp:
      "Las tolvas cuyo último conteo cerrado supera estos días aparecen en “Tolvas pendientes de conteo”.",
    countPolicySave: "Guardar política de conteos",
    settingsSaved: "Configuración guardada.",
    moduleDisabledTitle: "Módulo desactivado",
    complianceModuleDisabled:
      "Cumplimiento está desactivado para este inquilino. Un administrador puede habilitarlo en Consola de admin → Configuración del inquilino.",
    replenishmentModuleDisabled:
      "Reposición está desactivada para este inquilino. Un administrador puede habilitarla en Consola de admin → Configuración del inquilino.",
    transfersModuleDisabled:
      "Transferencias está desactivada para este inquilino. Un administrador puede habilitarla en Consola de admin → Configuración del inquilino.",
    ledgerModuleDisabled:
      "Correcciones de libro está desactivada para este inquilino. Un administrador puede habilitarla en Consola de admin → Configuración del inquilino.",
    feedMillModuleDisabled:
      "Planta de alimento está desactivada para este inquilino. Un administrador puede habilitarla en Consola de admin → Configuración del inquilino.",
    emailHelp: "Correo de acceso único dentro de este inquilino.",
    displayNameHelp: "Nombre que aparece en la bancada y en listas de usuarios.",
    passwordHelp: "Contraseña inicial (mínimo 8 caracteres). El usuario puede cambiarla después.",
    newPasswordHelp:
      "Déjalo vacío para mantener la contraseña actual; de lo contrario define una nueva (mín. 8 caracteres).",
    grantUserHelp:
      "Usuario que recibe el rol. Elige del directorio o pega el UUID del usuario.",
    grantRoleHelp:
      "Rol de sitio (inventory_manager, approver, veterinarian) o tenant_admin para acceso total al inquilino.",
    grantSiteHelp:
      "Granja/sitio donde aplica el rol. tenant_admin igual requiere un id de sitio en el registro de concesión.",
  },

  locations: {
    title: "Ubicaciones",
    subtitleSimple:
      "Arma la jerarquía sitio → galpón. El almacenamiento se crea automáticamente bajo cada galpón.",
    subtitle:
      "Arma la jerarquía sitio → galpón → corral → tolva. La desactivación suave retira un nodo sin borrarlo.",
    glossary:
      "Sitio = granja. Galpón = edificio. Corral = área de animales dentro del galpón. Tolva = punto de almacenamiento de alimento/medicamento/insumos donde se rastrea el stock.",
    glossarySimple:
      "Sitio = granja. Galpón = edificio (el almacenamiento se gestiona automáticamente bajo cada galpón hasta habilitar corral/tolva).",
    createSite: "Crear sitio",
    createBarn: "Crear galpón",
    createPen: "Crear corral",
    createBin: "Crear tolva",
    code: "Código",
    name: "Nombre",
    nameAsCode: "Nombre (también es el código)",
    timezone: "Zona horaria",
    country: "País",
    parentSiteId: "Seleccionar sitio",
    parentBarnId: "Id del galpón",
    parentPenId: "Id del corral",
    siteNameHelp:
      "Nombre de la granja. También es el código único (máx. 64 caracteres).",
    siteCountryHelp: "País ISO de la granja, desde el catálogo compartido de países.",
    siteTimezoneHelp:
      "Zona horaria de la granja, filtrada desde la entrada geo del país seleccionado.",
    barnSiteHelp: "Granja padre que tendrá este galpón.",
    barnNameHelp:
      "Nombre del edificio. También es el código único bajo el sitio (máx. 64 caracteres).",
    penBarnHelp: "UUID del galpón padre (del árbol abajo).",
    penCodeHelp: "Código corto opcional. Vacío genera un código hex de 8 caracteres.",
    penNameHelp: "Nombre visible de este corral de animales dentro del galpón.",
    binPenHelp: "UUID del corral padre (del árbol abajo).",
    binCodeHelp: "Código corto opcional. Vacío genera un código hex de 8 caracteres.",
    binNameHelp: "Nombre visible de esta tolva donde se rastrea el stock.",
    currentTree: "Árbol actual",
    noSites: "Aún no hay sitios. Crea el primero arriba.",
    inactive: "inactivo",
    deactivate: "Desactivar",
    deactivateSite: "Desactivar sitio",
    activateSite: "Activar sitio",
    activate: "Activar",
    barnLabel: "Galpón",
    penLabel: "Corral",
    binLabel: "Tolva",
    siteCreated: "Sitio creado.",
    barnCreated: "Galpón creado (almacenamiento por defecto adjunto).",
    barnCreatedAdvanced: "Galpón creado.",
    penCreated: "Corral creado.",
    binCreated: "Tolva creada.",
    deactivated: "{label} desactivado.",
    activated: "{label} activado.",
  },

  home: {
    title: "Inicio del sitio",
    subtitle:
      "Existencias derivadas para la tolva seleccionada. Los saldos salen del libro append-only.",
    selectBinPrompt: "Selecciona un galpón (o tolva) en el encabezado para ver contenidos.",
    duePromptTitle: "Tolvas pendientes de conteo",
    duePromptBody:
      "{count} tolva(s) están fuera de la ventana de conteo cíclico. Abre Conteos para completar un conteo físico.",
    duePromptCta: "Ir a Conteos",
    binContents: "Contenido de la tolva",
    noPositiveLines:
      "No hay líneas positivas en existencia. Recibe una línea de orden de compra para abastecer esta tolva.",
    lookupOnHand: "Consultar existencia",
    onHandResult: "{code} @ tolva {binId} = {qty} {uom}",
    binRequiredGuidanceQuery:
      "Selecciona un galpón o tolva en el encabezado antes de consultar existencia.",
    itemFallback: "Artículo",
  },

  catalog: {
    title: "Catálogo",
    subtitle:
      "Los productos de referencia son la identidad canónica. Los artículos son SKUs inventariables de proveedor ligados a un producto.",
    createItem: "Crear artículo de proveedor",
    createItemButton: "Crear artículo",
    classColumn: "Clase",
    itemClassSupply: "Insumo",
    itemClassFeedIngredient: "Ingrediente de alimento",
    itemClassMedicalProduct: "Producto médico",
    baseUomPlaceholder: "UdM base",
    baseUomHelp:
      "Unidad de inventario de este artículo (p. ej. kg, L, dosis). Todas las cantidades del libro usan esta UdM.",
    itemClassHelp:
      "Insumo, ingrediente de alimento o producto médico. Médico habilita campos de VFD y retiro.",
    requiresVfdHelp:
      "VFD = Veterinary Feed Directive (autorización veterinaria escrita para usar este producto medicado). Si está marcado, el consumo exige elegir ese VFD de forma explícita — nunca se selecciona solo.",
    withdrawalDaysHelp:
      "Días mínimos después de la última dosis antes de poder despachar animales (periodo de retiro).",
    storageConditionHelp:
      "Almacenamiento requerido para integridad del producto médico (ambiente, refrigerado o congelado).",
    controlledScheduleHelp: "Etiqueta opcional de sustancia controlada si aplica.",
    requiresVfd: "Requiere VFD",
    withdrawalDays: "Días de retiro",
    storageCondition: "Condición de almacenamiento",
    storageAmbient: "Ambiente",
    storageRefrigerated: "Refrigerado",
    storageFrozen: "Congelado",
    controlledScheduleOptional: "Programa controlado (opcional)",
    presentation: "Presentación",
    presentationHelp: "Tamaño de empaque / presentación de la etiqueta (p. ej. 100 ML, 10 KG).",
    presentationPlaceholder: "p. ej. 100 ML",
    stageApplicability: "Aplicabilidad por etapa",
    stageApplicabilityHelp: "Etapa productiva a la que aplica el producto (ambos, ceba o cría).",
    stageAmbos: "Ambos",
    stageCeba: "Ceba",
    stageCria: "Cría",
    supplierSku: "SKU del proveedor",
    supplierSkuHelp: "Código de producto del proveedor en la factura (opcional).",
    activeIngredient: "Principio activo",
    activeIngredientHelp: "Principio activo del producto médico (atributo buscable del catálogo).",
    supplier: "Proveedor",
    supplierHelp: "Proveedor preferido de este artículo (regístralo abajo si falta).",
    supplierOptional: "Proveedor (opcional)",
    unitPrice: "Precio unitario",
    unitPriceHelp: "Precio de lista de referencia por UdM base. Requiere moneda si se indica.",
    currency: "Moneda",
    currencyHelp: "Moneda del catálogo compartido (código ISO-4217).",
    registerSupplier: "Registrar proveedor",
    registerSupplierHelp: "Crea un proveedor y luego selecciónalo en el formulario del artículo.",
    supplierCreated: "Proveedor registrado.",
    supplierCodePlaceholder: "Código de proveedor",
    supplierNamePlaceholder: "Nombre del proveedor",
    createProduct: "Crear producto de referencia",
    createProductHelp:
      "Identidad canónica del producto (principio activo, presentación, etapa). Los SKUs de inventario se crean aparte.",
    createProductButton: "Crear producto",
    productCreated: "Producto de referencia creado.",
    createItemHelp:
      "SKU inventariable / pedible ligado a un producto de referencia — normalmente una oferta de proveedor con precio.",
    itemCreated: "Artículo de proveedor creado.",
    referenceProduct: "Producto de referencia",
    referenceProductHelp: "Producto canónico que representa este artículo inventariable.",
    itemCodeHelp: "Código SKU opcional. Vacío genera uno a partir del código del producto.",
    productsHeading: "Productos de referencia",
    itemsHeading: "Artículos de proveedor / SKUs",
    itemDetailTitle: "Artículo de proveedor",
    itemDetailSubtitle: "SKU almacenable vinculado a un producto de referencia.",
    itemDetailBreadcrumb: "Artículo",
    backToCatalog: "Volver al catálogo",
    viewItem: "Ver",
  },

  consume: {
    title: "Consumir por FEFO",
    subtitle:
      "Asigna varios productos en un solo envío. Cada línea usa vencimiento más próximo y luego recepción más antigua. Los productos médicos controlados requieren un VFD explícito por línea.",
    binPrefix: "Tolva",
    binRequiredGuidance: "Selecciona un galpón o tolva en el encabezado antes de consumir.",
    linesHeading: "Líneas de consumo",
    lineLabel: "Línea {n}",
    addLine: "Agregar producto",
    removeLine: "Quitar",
    linesRequiredTitle: "Se requieren líneas",
    linesRequiredGuidance: "Agrega al menos un producto con cantidad.",
    vfdRequiredTitle: "Se requiere VFD",
    vfdRequiredGuidance:
      "Los productos médicos que requieren VFD necesitan un id de VFD explícito en esa línea. Los VFD nunca se eligen solos.",
    confirmConsume:
      "¿Consumir {qty} {uom} de {code} desde la tolva seleccionada{vfdSuffix}?",
    confirmBulkConsume:
      "¿Consumir {count} línea(s) de producto desde la tolva seleccionada?\n{summary}",
    confirmVfdSuffix: " bajo VFD {vfdId}",
    consumedSuccess: "Consumido. Movimientos registrados: {count}",
    consumedBulkSuccess:
      "Consumidas {lines} línea(s) de producto. Movimientos registrados: {count}",
    selectItem: "Seleccionar artículo",
    vfdLabel: "VFD (obligatorio)",
    selectVfd: "Seleccionar VFD",
    noVfdsPrefix: "No hay VFD disponibles.",
    issueOne: "Emitir uno",
    consumeButton: "Consumir todas las líneas",
    vfdSelectHelp:
      "Autorización VFD explícita para este producto médico. Los VFD nunca se eligen automáticamente al consumir.",
  },

  procurement: {
    title: "Compras",
    subtitle:
      "Solicita productos para aprobación, convierte solicitudes aprobadas en OC y registra la llegada de mercancía.",
    tabOrders: "Órdenes",
    tabRequests: "Solicitudes",
    tabReceive: "Recibir en sitio",
    ordersIntro:
      "Crea y confirma órdenes de compra para la granja del encabezado. Al confirmar, las líneas quedan disponibles para la llegada.",
    requestsIntro:
      "Los trabajadores solicitan lo que el galpón necesita (sin proveedor ni precio). Los aprobadores deciden; los gestores de inventario convierten solicitudes aprobadas en órdenes de compra.",
    receiveIntro:
      "Registra la mercancía que llega al galpón/tolva de trabajo. Solo aparecen líneas de OC confirmadas — el stock siempre entra por un recibo de OC.",
    arrivalLocation: "Ubicación de llegada",
    noOrdersYet: "Aún no hay órdenes de compra. Crea una arriba.",
    noReceivableLines: "No hay líneas confirmadas para recibir. Confirma una OC en la pestaña Órdenes primero.",
    goToReceive: "Ir a recibir →",
    createPo: "Crear orden de compra",
    createRequest: "Solicitar productos",
    createRequestButton: "Enviar solicitud",
    requestCreated: "Solicitud de compra enviada.",
    requestApproved: "Solicitud aprobada.",
    requestRejected: "Solicitud rechazada.",
    requestCancelled: "Solicitud cancelada.",
    requestConverted: "Solicitud convertida en orden de compra.",
    requestInbox: "Bandeja de solicitudes",
    noRequestsYet: "No hay solicitudes de compra en este filtro.",
    filterStatus: "Filtro de estado",
    filterDraft: "Pendiente de aprobación",
    filterApproved: "Listas para OC",
    filterClosed: "Rechazadas / canceladas / convertidas",
    qtyRequestedPlaceholder: "Cant. solicitada",
    qtyRequestedHelp: "Cantidad necesaria en la unidad base del ítem.",
    noteOptional: "Nota (opcional)",
    noteHelp: "Contexto breve para el aprobador (p. ej. faltante en galpón, grupo animal).",
    approve: "Aprobar",
    reject: "Rechazar",
    convertToPo: "Convertir a OC",
    convertTitle: "Convertir a orden de compra",
    convertButton: "Crear OC desde solicitud",
    cancelPo: "Cancelar OC",
    poCancelled: "Orden de compra cancelada.",
    poNumberPlaceholder: "Número de OC",
    qtyOrderedPlaceholder: "Cant. pedida",
    unitCostPlaceholder: "Costo unitario",
    createPoButton: "Crear OC",
    poCreated: "Orden de compra creada.",
    poConfirmed: "OC confirmada.",
    poLineCancelled: "Línea de OC cancelada.",
    purchaseOrders: "Órdenes de compra",
    linesCount: "{count} líneas",
    cancelLine: "Cancelar línea",
    receiveTitle: "Recibir línea de OC en la ubicación de trabajo",
    confirmedPoLine: "Línea de OC confirmada",
    supplierOption: "Proveedor",
    destinationSite: "Orden para sitio",
    destinationSiteRequest: "Solicitud para sitio",
    qtyUomDefaultLine: "UdM (por defecto de la línea)",
    unitCostDefaultLine: "Costo unitario (por defecto de la línea)",
    lotCodePlaceholder: "Código de lote",
    receiveLot: "Recibir lote",
    binRequiredGuidanceReceive:
      "Selecciona un galpón (o tolva) destino en el encabezado antes de recibir.",
    receivedMedicalExpiry: "Recibido — los lotes médicos deben incluir vencimiento.",
    lineReceived: "Línea recibida en la ubicación de trabajo.",
    supplierHelp:
      "Proveedor que cumplirá esta orden de compra. Registra nuevos proveedores en Catálogo.",
    noSuppliersHint: "Aún no hay proveedores.",
    registerSuppliersInCatalog: "Registrar proveedores en Catálogo",
    destinationSiteHelp:
      "Granja a la que va esta orden — tomada de la ubicación de trabajo del encabezado (aún no es la tolva de recibo).",
    destinationSiteFromSpine: "Selecciona primero una ubicación de trabajo en el encabezado.",
    destinationSiteRequiredGuidance:
      "Selecciona un sitio y galpón (ubicación de trabajo) en el encabezado antes de crear una OC.",
    destinationSiteRequiredRequestGuidance:
      "Selecciona un sitio y galpón (ubicación de trabajo) en el encabezado antes de enviar una solicitud.",
    poNumberHelp: "Número de referencia externo o interno de la OC.",
    supplierInvoiceRef: "Ref. factura proveedor",
    supplierInvoiceRefHelp: "Número de factura del PDF del proveedor (p. ej. BIO 20267, FERI1889419).",
    supplierInvoiceRefPlaceholder: "Factura No (opcional)",
    qtyOrderedHelp: "Cantidad pedida en la línea de OC en la unidad indicada abajo.",
    unitCostHelp: "Costo por unidad de medida en la línea de OC.",
    confirmedPoLineHelp:
      "Línea de OC confirmada a recibir en el galpón/tolva del encabezado.",
    expiryDate: "Fecha de vencimiento",
    expiryDateHelp:
      "Fecha de vencimiento para lotes médicos. Muy recomendable para productos médicos.",
    currency: "Moneda",
    uomFromItem: "UdM (del ítem)",
    uomFromItemHelp: "Tomada de la unidad base del catálogo — no editable aquí.",
  },

  transfers: {
    title: "Transferencias",
    subtitle:
      "Completar una transferencia escribe exactamente dos movimientos opuestos en el libro y reubica el lote.",
    lotIdPlaceholder: "Id de lote",
    sourceBin: "Tolva origen",
    destinationBin: "Tolva destino",
    initiate: "Iniciar",
    complete: "Completar",
    initiated: "Transferencia iniciada.",
    completed: "Transferencia completada (movimientos emparejados en el libro).",
    cancelled: "Transferencia cancelada.",
    lotIdHelp: "UUID del lote a mover (desde recibo o detalle de existencia).",
    sourceBinHelp: "Tolva donde está el stock actualmente. Por defecto usa la selección del árbol.",
    destinationBinHelp: "Tolva que recibirá el lote al completar la transferencia.",
  },

  counts: {
    title: "Conteos físicos",
    subtitle:
      "Registra lo que contaste. Un envío cierra el conteo y publica un ajuste en el libro si la variación no es cero. Los conteos cerrados no se editan.",
    countedQtyPlaceholder: "Cant. contada",
    completeCount: "Completar conteo",
    openCount: "Abrir conteo",
    close: "Cerrar",
    adjustVariance: "Ajustar variación",
    binRequiredTitle: "Tolva requerida",
    binRequiredGuidance: "Selecciona un galpón o tolva antes de completar un conteo.",
    completedOk: "Conteo completado. El libro ya coincidía — sin ajuste.",
    completedAdjusted: "Conteo completado y variación registrada en el libro.",
    completedWithinTolerance: "Conteo completado. Variación dentro de tolerancia — sin ajuste.",
    completedNeedsApprover:
      "Conteo cerrado. La variación supera el umbral — pide a un aprobador del sitio que ajuste.",
    linesTitle: "Líneas contadas",
    addLine: "Agregar otro artículo",
    removeLine: "Quitar",
    approverLabel: "Aprobador (opcional)",
    approverHelp:
      "Por defecto eres tú. Elige un aprobador del sitio cuando la variación supera el umbral del inquilino.",
    approverSelf: "Yo (autoaprobación si la política lo permite)",
    openedWithLine: "Conteo abierto con línea.",
    closedMessage:
      "Conteo cerrado (inmutable). Ajusta las líneas con variación distinta de cero.",
    approverRequiredTitle: "Se requiere aprobador",
    approverRequiredGuidance:
      "Inicia sesión de nuevo para que el ajuste registre approved_by_user_id.",
    varianceAdjusted: "Ajuste de variación registrado en el libro.",
    countedLabel: "contado",
    expectedLabel: "esperado",
    varLabel: "var",
    adjustedLabel: "ajustado",
    countedQtyHelp: "Cantidad física que contaste en la tolva para este artículo.",
    onHandLabel: "Existencias (libro)",
    onHandInfoHint:
      "Lo esperado se captura del libro al completar; la variación es contado − esperado.",
    onHandLoading: "Cargando existencias…",
    uomFromItemHelp: "Fijada a la UdM base del artículo en el catálogo.",
    itemHelp:
      "Artículo almacenable del catálogo a contar. Las opciones muestran código, nombre, clase y UdM.",
    viewItemDetail: "Ver detalle del artículo",
    viewItemCounts: "Conteos de este artículo",
    filteredByItem: "Mostrando conteos de",
    clearItemFilter: "Ver todos los conteos",
    noCountsForItem: "Aún no hay líneas de conteo para este artículo.",
    noCountsYet: "Aún no hay conteos. Completa uno arriba.",
    occurredAtOptional: "Contado a las (opcional)",
    occurredAtHelp: "Déjalo en blanco para usar la hora del servidor (UTC ahora).",
    reliabilityTitle: "Confiabilidad",
    exceptionsTitle: "Variaciones sin ajuste",
    exceptionsEmpty: "No hay conteos cerrados esperando ajuste.",
    exceptionsHint: "Cerrados con desvío y sin ajuste en el libro — más antiguos primero.",
    dueTitle: "Tolvas pendientes de conteo",
    dueEmpty: "Ninguna tolva supera la ventana de {days} días.",
    dueHint: "El último conteo cerrado tiene más de {days} días.",
    daysAgo: "hace {days}d",
    hoursAgo: "hace {hours}h",
    lastClosed: "último cierre",
    useBin: "Usar esta tolva",
    ageLabel: "antigüedad",
  },

  ledger: {
    title: "Correcciones de libro",
    subtitle:
      "Inserta un ajuste inverso completo vinculado a una fila existente del libro. El hecho original permanece inmutable; el stock se corrige con una nueva transacción compensatoria.",
    correctionPosted: "Corrección registrada",
    originalPrefix: "original",
    correctionPrefix: "corrección",
    qtyPrefix: "cant",
    formTitle: "Corregir por id de transacción original",
    formHint:
      "Usa un id de transacción del libro de recepción, consumo, transferencia o ajuste de conteo. Re-corregir el mismo original se rechaza.",
    originalTxPlaceholder: "Id input_transaction original (UUID)",
    postCorrection: "Registrar corrección vinculada",
    originalTxHelp:
      "UUID input_transaction de la fila original del libro a revertir por completo con una corrección vinculada.",
  },

  replenishment: {
    title: "Reposición",
    subtitle:
      "Los borradores nunca se aprueban solos. Las aprobaciones usan versionado optimista; el despacho requiere aprobación.",
    stockPolicyTitle: "Política de stock (punto de reorden derivado)",
    avgDailyDemand: "Demanda diaria prom.",
    leadTimeDays: "Días de lead time",
    safetyStock: "Stock de seguridad",
    savePolicy: "Guardar política",
    policySaved: "Política guardada. El punto de reorden es derivado — no editable manualmente.",
    activePolicies: "Políticas activas",
    noPolicies: "Aún no hay políticas de stock.",
    policyInactive: "inactivo",
    policySummary: "PR {rop} {uom} · seguridad {safety} · LT {days}d",
    evaluateHint: "Ejecuta evaluación para crear borradores de solicitudes con políticas incumplidas.",
    evaluatePolicies: "Evaluar políticas",
    evaluateResult:
      "Evaluadas {evaluated} políticas · creados {created} borradores · omitidos {skipped} duplicados. Los borradores no se aprueban solos.",
    noRequests: "Aún no hay solicitudes de reposición.",
    suggestPrefix: "Sugerir",
    approve: "Aprobar",
    reject: "Rechazar",
    dispatch: "Despachar",
    requestApproved: "Solicitud aprobada.",
    requestRejected: "Solicitud rechazada.",
    dispatched: "Despachado.",
    binRequiredGuidance: "Selecciona un galpón o tolva para la política de stock.",
    avgDailyDemandHelp:
      "Unidades promedio consumidas por día en esta tolva (misma UdM que la política).",
    leadTimeDaysHelp:
      "Lead time del proveedor o interno en días enteros antes de que llegue la reposición.",
    safetyStockHelp:
      "Cantidad de colchón sobre el stock de ciclo mientras esperas la reposición.",
  },

  compliance: {
    title: "Cumplimiento",
    subtitle:
      "Los veterinarios emiten y revocan VFD. El consumo debe pasar una compuerta VFD explícita — nunca auto-selección.",
    animalGroup: "Grupo animal",
    issueVfd: "Emitir VFD",
    authorizationCode: "Código de autorización",
    medicalItem: "Artículo médico",
    animalGroupOption: "Grupo animal",
    doseLimit: "Límite de dosis",
    doseUom: "UdM de dosis",
    issueVfdButton: "Emitir VFD",
    revoke: "Revocar",
    revokedSuffix: "revocado",
    groupCreated: "Grupo animal creado.",
    vfdIssued: "VFD emitido (fila de versión inmutable).",
    vfdRevoked: "VFD revocado (ventana de validez sin cambios).",
    vfdEvidence: "Evidencia VFD",
    vfdIdPlaceholder: "Id de VFD",
    load: "Cargar",
    withdrawalClearance: "Autorización de retiro",
    compute: "Calcular",
    animalGroupSiteHelp: "Granja/sitio donde se gestiona este grupo animal.",
    authorizationCodeHelp: "Código oficial de autorización VFD del veterinario.",
    medicalItemHelp: "Artículo médico del catálogo cubierto por este VFD.",
    animalGroupHelp: "Grupo animal (lote/rebaño) al que aplica el VFD.",
    doseLimitHelp: "Dosis total máxima permitida bajo este VFD en la UdM de dosis.",
    doseUomHelp: "Unidad del límite de dosis (p. ej. mg, mL, dosis).",
    validFrom: "Válido desde",
    validTo: "Válido hasta",
    validFromHelp: "Inicio de la ventana de validez del VFD (hora local).",
    validToHelp: "Fin de la ventana de validez del VFD (hora local).",
    vfdIdHelp: "UUID del VFD emitido para cargar el JSON de evidencia inmutable.",
    clearanceGroupHelp: "Grupo animal para evaluar autorización de retiro.",
    clearanceItemHelp:
      "Artículo médico a verificar contra consumo y reglas de retiro.",
  },

  feedMill: {
    title: "Planta de alimento",
    subtitle:
      "La producción de planta no es stock de granja. Un lote de alimento no tiene saldo en tolva hasta un recibo o transferencia posterior en el libro.",
    createRationVersion: "Crear versión de ración",
    targetStage: "Etapa objetivo",
    feedIngredient: "Ingrediente de alimento",
    pctInclusion: "% inclusión",
    createRation: "Crear ración",
    rationCreated: "Versión de ración creada. Las líneas de inclusión deben sumar 100.",
    recordBatch: "Registrar lote de planta",
    rationOption: "Ración",
    millLotCode: "Código de lote de planta",
    recordBatchButton: "Registrar lote",
    batchRecorded:
      "Lote de planta registrado. No es inventario de granja hasta recibir/transferir.",
    rationsHeading: "Raciones",
    batchesHeading: "Lotes",
    version: "Versión",
    rationNameHelp: "Nombre legible de esta versión de la fórmula de ración.",
    rationVersionHelp: "Número de versión; incréméntalo cuando cambie la fórmula.",
    targetStageHelp: "Etapa productiva a la que apunta esta ración (p. ej. destete, finalización).",
    feedIngredientHelp: "Ingrediente de alimento del catálogo incluido en la línea de ración.",
    pctInclusionHelp:
      "Porcentaje de este ingrediente en la ración (todas las líneas deben sumar 100).",
    rationSelectHelp: "Versión de ración usada para producir este lote de planta.",
    millLotCodeHelp:
      "Código de lote asignado en planta (no es inventario de granja hasta recibirlo).",
  },

  errors: {
    vfdAuthorizationRequired:
      "Selecciona un VFD aplicable en Cumplimiento antes de consumir este producto médico. Los VFD nunca se eligen solos.",
    doseLimitExceeded:
      "Este consumo excedería el límite de dosis del VFD. Reduce la cantidad o modifica el VFD.",
    staleVersion:
      "Otra persona decidió esta solicitud. Recarga la última versión y aprueba o rechaza de nuevo.",
    idempotencyKeyConflict:
      "Esta Idempotency-Key ya se usó con otro payload. Inicia un nuevo envío.",
    insufficientStock:
      "Existencia insuficiente para asignación FEFO en esta tolva.",
    ledgerTransactionNotFound:
      "Ninguna fila del libro coincide con ese id de transacción en tu inquilino. Pega el UUID input_transaction original.",
    ledgerAlreadyCorrected:
      "Esa fila del libro ya tiene una corrección vinculada. Las correcciones son únicas por original.",
    correctionQuantityMismatch:
      "La corrección debe revertir por completo la cantidad original y permanecer vinculada.",
    linkedCorrectionRequired:
      "La corrección debe revertir por completo la cantidad original y permanecer vinculada.",
    forbiddenGuidance:
      "Tu concesión de rol no permite esta acción. Pide a un administrador del inquilino o a un inventory_manager que asigne el rol correcto.",
    penBinHierarchyDisabled:
      "La jerarquía corral/tolva está desactivada para este inquilino. Actívala en Consola de admin → Configuración del inquilino.",
    moduleDisabled:
      "Este módulo está desactivado para tu inquilino. Pide a un administrador que lo habilite en Consola de admin → Configuración del inquilino.",
    varianceWithinTolerance:
      "La variación está dentro de la tolerancia del inquilino. No se publica ajuste en el libro por desvío suave.",
    countDistinctApproverRequired:
      "Esta variación supera el umbral del inquilino. Un aprobador del sitio distinto del contador debe aprobar el ajuste.",
    duplicateUserEmail: "Ese correo ya está registrado en este inquilino. Usa otro correo.",
    userNotFound: "No existe un usuario con ese id en este inquilino.",
    validationError: "Revisa los campos resaltados e intenta de nuevo.",
    duplicateLocationCode:
      "Ese código de ubicación ya existe bajo el mismo padre. Usa otro código.",
    locationNotFound: "Ninguna ubicación coincide con ese id en tu inquilino.",
    invalidCredentials: "Correo o contraseña incorrectos para este inquilino.",
    duplicateInventoryItemCode:
      "Ese código de artículo de inventario ya existe. Usa otro código.",
    defaultGuidance:
      "Revisa el mensaje anterior e intenta de nuevo, o abre la pantalla relacionada en la bancada.",
  },
};
