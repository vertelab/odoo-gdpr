# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Flytta supplementary measures till det kanoniska fältet.

VARFÖR pre-migrate och inte post: från 18.0.1.1.0 är
`transfer_supplementary_measures` ett `related`-fält mot
`transfer_safeguards`. Efter uppgraderingen ägs kolumnen av det kanoniska
fältet, och det gamla värdet skrivs över vid första compute. Vi måste alltså
läsa det gamla värdet INNAN modellen laddas om.

VARFÖR SQL och inte ORM: i pre-migrate är den nya fältdefinitionen ännu inte
registrerad. Vi rör därför tabellen direkt, med tabell- och kolumnnamn som
Odoo härleder (punkter → understreck).

VARFÖR konflikter rapporteras: om båda fälten är satta med olika värde kan
migreringen inte veta vilket som är rätt. Det kanoniska vinner (det är
basmodulens fält och det rapporten läser), men antalet loggas så att någon kan
granska dem i stället för att upptäcka tyst dataförlust.
"""

import logging

_logger = logging.getLogger(__name__)

TABLE = "gdpr_inventory"
CANONICAL = "transfer_safeguards"
MIRROR = "transfer_supplementary_measures"


def migrate(cr, version):
    if not version:
        # Färsk installation — det finns inget gammalt värde att flytta.
        return

    cr.execute(
        """
        SELECT column_name, data_type
          FROM information_schema.columns
         WHERE table_name = %s
           AND column_name IN (%s, %s)
        """,
        (TABLE, CANONICAL, MIRROR),
    )
    types = dict(cr.fetchall())
    if MIRROR not in types or CANONICAL not in types:
        # Antingen är kolumnen redan borta (uppgradering från en version där
        # den aldrig fanns), eller så är det kanoniska fältet inte skapat än.
        # Inget att göra — men säg det, så en tyst no-op inte förväxlas med
        # en lyckad migrering.
        _logger.info(
            "gdpr_inventory_templates: transfer fields not both present (%s); "
            "nothing to migrate",
            sorted(types),
        )
        return

    # Skrivningen ska hamna i det kanoniska fältets egen typ (jsonb medan
    # fältet är översatt, text om det inte är det). Vi bygger casten ur
    # katalogen i stället för att anta.
    canonical_type = types[CANONICAL]
    write_expr = f"{MIRROR}::text::{canonical_type}"

    # Konflikter: båda satta, olika värde. Det kanoniska vinner.
    #
    # Kolumntyperna kan skilja sig — före uppgraderingen är spegeln jsonb
    # (fältet var translate=True), efter är den text (en icke-översatt
    # related). Vi jämför därför som text, annars faller `text <> jsonb`.
    cr.execute(
        f"""
        SELECT id
          FROM {TABLE}
         WHERE {MIRROR} IS NOT NULL
           AND {CANONICAL} IS NOT NULL
           AND {MIRROR}::text <> {CANONICAL}::text
        """
    )
    conflicts = [row[0] for row in cr.fetchall()]

    # Kopior: spegeln satt, kanoniska tomt.
    cr.execute(
        f"""
        UPDATE {TABLE}
           SET {CANONICAL} = {write_expr}
         WHERE {MIRROR} IS NOT NULL
           AND {CANONICAL} IS NULL
        RETURNING id
        """
    )
    copied = [row[0] for row in cr.fetchall()]

    _logger.info(
        "gdpr_inventory_templates: copied %s supplementary measures into %s",
        len(copied),
        CANONICAL,
    )
    if conflicts:
        _logger.warning(
            "gdpr_inventory_templates: %s inventories had both transfer fields "
            "set with different values; the canonical field %s was kept. "
            "Inventory ids: %s",
            len(conflicts),
            CANONICAL,
            conflicts,
        )
