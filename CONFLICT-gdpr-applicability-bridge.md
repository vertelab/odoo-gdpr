# Konflikt: gdpr_applicability/models/gdpr_inventory_bridge.py

**Tid:** 2026-11-30 08:10
**Vad:** Två sessioner bygger samma brygga (task 5.6 i `gdpr-applicability-matrix`).

## Problemet

`gdpr_applicability/models/gdpr_inventory_bridge.py` har:

```python
_inherit = "gdpr.inventory"
```

men `gdpr_applicability/__manifest__.py` har **inte** `gdpr_inventory` i
`depends` — och ska inte ha det (design D4: matrisen ska installeras utan
behandlingsregistret).

Verifierat:

```
odoo --init gdpr_applicability
  TypeError: Model 'gdpr.inventory' does not exist in registry.
```

Modulen går alltså inte att installera ensam med filen på plats.

## Lösningen som redan är byggd och committad

`gdpr_applicability_inventory/` (commit `5c32b44`) — egen bryggmodul med
`depends: [gdpr_applicability, gdpr_inventory]` och `auto_install: True`.
Samma uppdelning som `gdpr_law`/`gdpr_law_ai` och
`document_law`/`document_law_ai`.

Verifierat: `--init gdpr_applicability_inventory` installerar båda, 0 ERROR.

## Vad som behöver göras

Ta bort:
- `gdpr_applicability/models/gdpr_inventory_bridge.py`
- raden `from . import gdpr_inventory_bridge` i `gdpr_applicability/models/__init__.py`

Behåll `gdpr_applicability_inventory/`.
