# GDPR law source — agentuppgifter

Repot är `/usr/share/odoo-gdpr`, gren `18.0`, Odoo 18.0-20261128.
Ändringen är `gdpr-law-source` i `/home/waland/plan/odoo-gdpr/openspec/changes/gdpr-law-source/`.

## Läs först

1. `openspec/changes/gdpr-law-source/proposal.md`
2. `openspec/changes/gdpr-law-source/design.md` — **D1–D8 är bindande beslut**
3. `openspec/changes/gdpr-law-source/specs/*/spec.md` — kraven
4. `openspec/changes/gdpr-law-source/tasks.md` — din sektion

## Fem obligatoriska regler

1. **Commit var 30:e minut.** Låt inte arbete ligga ocommittat om du får slut på tid.
2. **Verifiera i färsk testdatabas:**
   ```bash
   sudo -n -u postgres dropdb --if-exists tst_gdprlaw
   sudo -n -u postgres createdb tst_gdprlaw
   sudo -n -u postgres psql -d tst_gdprlaw -c "CREATE EXTENSION IF NOT EXISTS age, vector;"
   odoo -d tst_gdprlaw --addons-path=/usr/share/odoo-gdpr,/usr/share/core-odoo/addons \
        --init gdpr_law --stop-after-init --without-demo=all 2>&1 | tee /tmp/init.log
   grep -c "^ERROR" /tmp/init.log
   ```
   `0` ERROR är godkänt. Varningar är inte fel.
3. **Kör ALDRIG `--test-enable` mot kod som skapar OKF-koncept utan att mocka
   `_embedding_provider`.** Anropet går till Bifrost, blockeras av testramverket
   och retryar i oändlighet (mätt: 292 blockerade anrop, 6 min utan framsteg).
4. **Overifierat arbete är ett GODKÄNT utfall.** Rapportera, sitt inte kvar.
5. **DEPLOYA ALDRIG till ledningssystem.** Bara testdatabaser.

## Fällor

| Symptom | Vad det är |
|---|---|
| `schema "ag_catalog" does not exist` | `CREATE EXTENSION age` saknades före `--init`. Inte ett kodfel. |
| `checkmodule` → `WARN: exited with code 1` | Wrappern tolkar vilken varning som helst som fel. Använd rå `odoo --init`. |
| `ERROR: expected 1024 dimensions` i testlog | Oftast ett förväntat undantag. Räkna `FAIL:`/`ERROR: Test`. |

## Filer du äger

Ändra **bara** filer i din sektion. Läser du en annan moduls fil — ändra den inte.
Vill du lägga till en testklass i en delad testfil: **lägg till**, ändra inte befintlig kod.

## När du är klar

- Bocka av dina tasks i `tasks.md`: `- [ ]` → `- [x]`
- Committa med engelsk commit-text (källkod och commits är alltid engelska)
- Rapportera: vad som är klart, vad som är overifierat, vilka riktiga buggar du hittade
