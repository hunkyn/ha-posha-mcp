# Posha MCP Client for Home Assistant

A Home Assistant custom integration that connects Home Assistant to an MCP server such as the Posha kitchen robot (`https://mcp.posha-api.com/mcp`).

It is based on Home Assistant's built-in **Model Context Protocol Client** integration, with two changes:

1. **Tool schemas are cleaned before loading.** Home Assistant's schema converter rejects some valid JSON Schema keywords. Posha's rating tool uses `multipleOf: 0.5` for half-star ratings, and that single tool made the whole Posha connection fail with:

   ```
   Error converting schema MultipleOf factor must be a non-zero whole number
   ```

   The integration removes unsupported keywords such as a fractional `multipleOf` (the minimum and maximum still apply), replaces `const` with a single-value `enum`, and keeps the first type of a list of types.
2. **A bad tool is skipped, not fatal.** If one tool still cannot be converted, it is left out with a warning in the log, and the other tools load normally.

The tools appear as a set of AI tools in Home Assistant, named after the server (for example **Posha**). Use them with an AI conversation agent in Assist (OpenAI, Google Gemini, Anthropic or Ollama).

The integration also polls Posha's `get_current_cook` tool every 60 seconds and creates status sensors, so you can show live cooking status on a dashboard and use it in automations.

Requires Home Assistant 2026.12 or newer. Tested on Home Assistant OS 2026.12.3.

## Status sensors

| Entity | What it shows |
| --- | --- |
| `sensor.posha_status` | `cooking`, `paused`, `idle` or `unknown`. Its entity picture is the animated Posha icon while cooking and the plain Posha icon otherwise. Attributes: recipe, step, message, minutes remaining, expected finish, last cook. |
| `sensor.posha_recipe` | Name of the recipe being cooked, or `—` when idle. |
| `sensor.posha_step` | Current step (or the step message), or `—` when idle. |
| `sensor.posha_minutes_remaining` | Minutes left (unit: min), or `0` when idle. |
| `sensor.posha_expected_finish` | Expected finish time as text (for example `6:45 PM`), or `—` when idle. The exact timestamp is in the `datetime` attribute. |
| `image.posha_cooking_image` | The animated Posha icon while cooking, and the plain Posha icon when paused or idle. |

All sensors and the `image.posha_cooking_image` entity belong to one **Posha** device. If the status call fails, the sensors become unavailable until the next good poll; the AI tools keep working. The placeholder values keep dashboard tiles visible while nothing is cooking.

## Dashboard cards

One card with the animated Posha icon and all sensor values. The image glows while cooking and shows Posha's official icon for idle and paused. All keys below are supported by the visual card editor.

```yaml
type: picture-glance
title: Posha
image_entity: image.posha_cooking_image
fit_mode: contain
entities:
  - entity: sensor.posha_status
  - entity: sensor.posha_recipe
  - entity: sensor.posha_step
  - entity: sensor.posha_minutes_remaining
  - entity: sensor.posha_expected_finish
```

Skyrotter Appliance Cards (`custom:appliance-generic-card`) work too:

```yaml
type: custom:appliance-generic-card
name: Posha
entity: sensor.posha_status
image_off: https://mcp.posha-api.com/icon.png
image_on: https://raw.githubusercontent.com/hunkyn/ha-posha-mcp/main/assets/posha_cooking.gif
dim_when_off: false
show_toggle: false
extra_tiles:
  - entity: sensor.posha_recipe
    name: Recipe
  - entity: sensor.posha_step
    name: Step
  - entity: sensor.posha_minutes_remaining
    name: Minutes left
  - entity: sensor.posha_expected_finish
    name: Finish
```

Icon-only card, if you prefer just the picture with the state below it:

```yaml
type: picture-entity
entity: sensor.posha_status
show_entity_picture: true
name: Posha
```

Details card with all sensors, without an image:

```yaml
type: entities
title: Posha
entities:
  - entity: sensor.posha_status
  - entity: sensor.posha_recipe
  - entity: sensor.posha_step
  - entity: sensor.posha_minutes_remaining
  - entity: sensor.posha_expected_finish
```

Example automation: send a phone notice when cooking ends.

```yaml
trigger:
  - trigger: state
    entity_id: sensor.posha_status
    from: cooking
    to: idle
    for: "00:01:00"
action:
  - action: notify.mobile_app_your_phone
    data:
      message: "Posha finished cooking."
```

## Install with HACS

1. In HACS, open **Integrations**, select the three-dot menu, then **Custom repositories**.
2. Add `https://github.com/hunkyn/ha-posha-mcp` as an **Integration** repository.
3. Search for **Posha MCP Client** in HACS, install it, and restart Home Assistant.

## Install by hand

Copy the `custom_components/posha_mcp` folder into your Home Assistant `config/custom_components` folder and restart Home Assistant.

## Set up

1. Register an OAuth client with the Posha sign-in server. Posha's server supports automatic client registration; run this once and keep the returned `client_id` and `client_secret`:

   ```bash
   curl -X POST 'https://ripe-treasure-71.authkit.app/oauth2/register' \
     -H 'Content-Type: application/json' \
     --data '{"client_name":"Home Assistant","redirect_uris":["https://my.home-assistant.io/redirect/oauth"],"grant_types":["authorization_code","refresh_token"],"response_types":["code"],"token_endpoint_auth_method":"client_secret_post","scope":"openid profile offline_access"}'
   ```

2. Go to **Settings > Devices & services > Add integration** and select **Posha MCP Client**.
3. Enter `https://mcp.posha-api.com/mcp`.
4. When Home Assistant asks for the OAuth Client ID and Client Secret, enter the values from step 1. Then sign in with your Posha account and approve access.
5. Open the settings of your AI conversation agent (for example, OpenAI) and, under **AI tools**, select **Posha**.

## Notes

- The built-in **Model Context Protocol Client** entry for the same URL is not needed. Remove it if it is still trying to set up.
- OAuth tokens are stored and refreshed by Home Assistant's standard OAuth flow. The client secret is stored in Home Assistant's Application Credentials.

## Credits and license

The code is derived from the `mcp` integration in [Home Assistant Core](https://github.com/home-assistant/core/tree/dev/homeassistant/components/mcp), Copyright Home Assistant contributors, licensed under the Apache License 2.0. See `LICENSE`.
