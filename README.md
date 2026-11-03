# Hetzner Storage Box voor Home Assistant

Custom integration die je Hetzner Storage Boxes ophaalt via de nieuwe Hetzner API
(`GET https://api.hetzner.com/v1/storage_boxes`) en per box een apparaat met sensoren aanmaakt.

## Entiteiten per box

| Entiteit | Toelichting |
|---|---|
| Gebruikt / Gebruikt door data / Gebruikt door snapshots | `stats.size`, `size_data`, `size_snapshots` (in GiB, eenheid aanpasbaar) |
| Vrij, Capaciteit | capaciteit = `storage_box_type.size` |
| Bezetting | % van de capaciteit |
| Groei (24u) | groei in de afgelopen ~24 uur |
| Groei per dag (gem. 7d) | gemiddelde dagelijkse groei over 7 dagen |
| Dagen tot vol | vrije ruimte / gem. groei (7d, anders 24u); leeg als de box niet groeit |
| Status | active / initializing / locked |
| Bijna vol (binary sensor) | `on` zodra bezetting ≥ drempel |

De groeisensoren hebben historie nodig: de integratie bewaart elk uur een meetpunt
(8 dagen, in `.storage/hetzner_storagebox.<entry_id>`). Ze krijgen na 24 uur
resp. 7 dagen na installatie voor het eerst een waarde.

## Meldingen

* Bij het overschrijden van de drempel (standaard 90%, instelbaar via *Configureren*)
  maakt de integratie een persistent notification in HA en vuurt ze het event
  `hetzner_storagebox_threshold_reached` af. Zakt de bezetting weer >1% onder de drempel,
  dan verdwijnt de melding.
* Voor een push-melding op je telefoon:

```yaml
alias: Storage Box bijna vol
triggers:
  - trigger: event
    event_type: hetzner_storagebox_threshold_reached
actions:
  - action: notify.mobile_app_<jouw_telefoon>
    data:
      title: "Storage Box {{ trigger.event.data.name }} bijna vol"
      message: "Bezetting {{ trigger.event.data.usage_percent }}% (drempel {{ trigger.event.data.threshold }}%)"
```

## Installatie

1. Maak in de Hetzner Console een API-token (project → Security → API tokens, *Read* volstaat).
2. Kopieer `custom_components/hetzner_storagebox` naar `/config/custom_components/`.
   Bijvoorbeeld via de *Terminal & SSH*- of *Samba*-add-on:
   ```bash
   git clone ssh://git@gitea.scriptict.nl:7890/tim/ha-hetzner-storagebox.git /tmp/hsb
   cp -r /tmp/hsb/custom_components/hetzner_storagebox /config/custom_components/
   ```
   (HACS ondersteunt alleen GitHub-repo's; `hacs.json` is er voor als je hem ooit naar GitHub zet.)
3. Herstart HA → Instellingen → Apparaten & diensten → Integratie toevoegen → *Hetzner Storage Box*.

Vereist Home Assistant 2025.2 of nieuwer.

## Tests

```bash
uv run --no-project --python 3.13 --with pytest --with pytest-homeassistant-custom-component pytest -q tests
```
