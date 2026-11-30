"""Invoice OCR boilerplate that must never become merchandise or Kev triage input.

Strong patterns always drop. Weak header keywords (plazo, crédito, …) drop only when
the line has no product signal, so real SKU/unit rows are not collateral damage.
"""

from __future__ import annotations

import re
import unicodedata

# Always noise — invoice identity, contacts, banks, DIAN/SAP footers, lot-only meta.
_STRONG_BOILERPLATE_RE = re.compile(
    r"^(?:total|subtotal|neto\s+a\s+pagar|p[aá]gina|page|cufe|nit|fecha|observaciones|"
    r"factura|resoluci[oó]n|rango\s+autorizado|medios?\s+de\s+pago|son\s*:|"
    r"desc\s*%|descuento|dto\s*%)\b|"
    r"\b(?:pbx|tel[eé]fono|tel\.?|cel\.?|celular|fax|whatsapp|m[oó]vil|phone)\b|"
    r"\bcontacto\s*:|"
    r"\b(?:factura\s+electr[oó]nica|factura\s+de\s+venta|n[uú]mero\s+de\s+(?:factura|recibo)|"
    r"invoice\s*(?:no|number|#)|feri[\s\-]+\d+|prefijo\s*:)\b|"
    r"\b(?:s\.?\s*a\.?\s*s\.?|s\.?\s*a\.?|ltda|llc|inc)\b.*\b\d{6,}-?\d\b|"
    r"\b\d{6,}-?\d\b.*\b(?:s\.?\s*a\.?\s*s\.?|s\.?\s*a\.?|ltda)\b|"
    r"\b(?:razon\s+social|adquiriente|emisor)\b|"
    r"\b(?:cliente|nit)\s*:|"
    r"\b(?:banco|bancolombia|davivienda|bbva|occidente|agrario|caja\s+social|"
    r"ahorros?|aho\.?|corriente|cuenta|convenio|transferencia|pse|nequi|daviplata|"
    r"a\s+nombre\s+de|beneficiario|nit\s*:?\s*\d)\b|"
    r"\b(?:representante\s+legal|dir\.?\s*de\s+entrega|direcci[oó]n\s+de\s+entrega|"
    r"mod\s+y/?o\s+plazo)\b|"
    r"^\s*cr[eé]dito\s*,?\s*\d|"
    # Lot / expiry rows that *start* as meta (not mid-line ``… LOTE:`` on a product).
    r"^\s*(?:venc\.?|lote|cant\s*lote|cantlote)\s*:|"
    r"^\s*son\s*:|"
    r"\bdesde\s+feri\b|"
    r"\b(?:basado\s+en\s+(?:ofertas|pedidos|entregas)|ofertas\s+de\s+ventas|"
    r"pedidos\s+de\s+cliente|fabricante\s+de\s+software|proveedor\s+tecnol[oó]gico|"
    r"sap\s+colombia|facture\s+sas)\b|"
    r"\b(?:intereses?\s+de\s+mora|cheque\s+devuelto|c[oó]digo\s+de\s+comercio|"
    r"t[ií]tulo\s+valor|no\s+se\s+aceptan\s+devoluciones|nombre\s+c\.?c\.?\s+y\s+sello)\b|"
    r"\b(?:protecci[oó]n\s+de\s+datos|ley\s+1581|ley\s+1266|ley\s+2300|"
    r"autorizo\s+al\s+emisor|entidades\s+de\s+riesgo|firma\s+digital)\b|"
    # DIAN / SIESA signature and bare base64 / hex blobs (no product words).
    r"^[A-Za-z0-9+/]{48,}={0,2}$|"
    r"^[a-f0-9]{40,}$|"
    # Cold-chain *banner* without pack/SKU signals is handled below; bare banner phrase:
    r"^\s*\d[\d.,\s]*productos?\s+con\s+cadena\s+fr|"
    r"^\d{7,15}\s+[A-ZÁÉÍÓÚÑ]|"
    r"^\d{4,6}\s+[A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñ]+\s+\d{4}\s+\d{1,2}\s+\d{1,2}\b|"
    r"^\d{7,15}\s*$|"
    # Numeric-only totals / OCR crumbs (no letters).
    r"^[\d\s.,*$]+$",
    re.IGNORECASE,
)

# Header-ish / lot-label words that appear on real product OCR — noise only without product signal.
_WEAK_BOILERPLATE_RE = re.compile(
    r"\b(?:plazo|cr[eé]dito|credito|d[ií]as?\s+de\s+pago|fecha\s+vencimiento|"
    r"cadena\s+fr[ií]o|venc\.?\s*:|lote\s*:|cantlote|cant\s*lote)\b",
    re.IGNORECASE,
)

_ADDRESS_RE = re.compile(
    r"\b(?:carrera|calle|avenida|diagonal|transversal|barrio|municipio|ciudad|departamento)\b|"
    r"\b(?:cll|cra|cr|av|cl)\.?\s*\d|"
    r"\b(?:no\.?|n[°º]|#)\s*\d|"
    r"\b(?:sur|norte|este|oeste)\b\s*\d|"
    r"\b(?:of\.?|oficina)\s*\d",
    re.IGNORECASE,
)

_CITY_REGION_RE = re.compile(
    r"\b(?:medell[ií]n|bogot[aá]|cali|barranquilla|cartagena|bucaramanga|pereira|"
    r"manizales|c[uú]cuta|antioquia|cundinamarca|valle|atl[aá]ntico|santander)\b",
    re.IGNORECASE,
)

_PRODUCT_SIGNAL_RE = re.compile(
    r"\b(?:unidad|und\.?|fco|frasco|blla|bolsa|bto|caja|tablet(?:as?)?|dosis|amp|iny|"
    r"alcohol|vacuna|vitamina|amoxicil|ivermect|porcilis|butazin|premezcla|"
    r"mineral|concentrad|suero|antiparas|desparasit)\b|"
    r"(?<!\d)\d{1,3}(?:-\d{1,3}){2,}-\d+\b|"
    r"(?<![A-Za-z])(?:kg|g|lts?|lt|ml|mg)(?![A-Za-z])",
    re.IGNORECASE,
)

_PHONE_CITY_RE = re.compile(r"^\s*\d{7,15}\s+.+$")


def _fold(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.upper())
    letters = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"[^A-Z0-9]+", " ", letters).strip()


def has_product_signal(text: str) -> bool:
    """True when OCR shows SKU / pack unit / known product wording."""
    return bool(_PRODUCT_SIGNAL_RE.search(text))


def is_receipt_boilerplate_line(text: str) -> bool:  # pylint: disable=too-many-return-statements
    """True for invoice OCR that must not be treated as stocked merchandise."""
    stripped = text.strip()
    if not stripped:
        return True
    if _STRONG_BOILERPLATE_RE.search(stripped):
        return True
    folded = _fold(stripped)
    if re.search(r"\b(S A S|S A|LTDA)\b", folded) and re.search(r"\b\d{6,}\s*\d\b", folded):
        return True

    product = has_product_signal(stripped)

    if _WEAK_BOILERPLATE_RE.search(stripped) and not product:
        return True
    # Pure phone + city/region (e.g. ``3117090922 MEDELLIN ANTIOQUIA``).
    if _PHONE_CITY_RE.match(stripped) and _CITY_REGION_RE.search(stripped) and not product:
        return True
    # Postal/city/date blobs without product signals.
    if _CITY_REGION_RE.search(stripped) and re.search(r"\b20\d{2}\b", stripped) and not product:
        return True
    if _ADDRESS_RE.search(stripped) and not product:
        return True
    # Long legal / policy footers.
    return bool(
        len(stripped) > 140
        and re.search(
            r"\b(?:pago|cliente|autoriza|obligan|sanci[oó]n|devoluci|cheque|mora)\b",
            stripped,
            re.IGNORECASE,
        )
    )
