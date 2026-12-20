# HASS Oh Dear

[![Latest Version][ico-version]][link-releases]
[![Software License][ico-license]](LICENSE.md)
[![Build Status][ico-github-actions]][link-github-actions]
[![Buy us a tree][ico-treeware-gifting]][link-treeware-gifting]

An [Oh Dear](https://ohdear.app) sensor for Home Assistant

Oh Dear monitors the health of your websites: uptime, SSL certificates, broken links, DNS, scheduled tasks and more.
This integration adds each Oh Dear site you choose as a device, with:

- A sensor for each of the site's checks, showing the result of its latest run (`succeeded`, `warning`, `failed`,
  `pending` or `errored-or-timed-out`), plus a status sensor combining them
- Response time, from the performance check
- Certificate expiry and domain expiry, when the site has those checks
- Uptime over the last 30 days
- A switch for each check to enable or disable it, and a button to run it now (disabled by default)

## Install

### Via the Home Assistant Marketplace

[![Open this repository in the Marketplace of your Home Assistant instance.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=owenvoke&repository=hass-ohdear&category=integration)

1. Click the button above, or open the Marketplace in Home Assistant and search for `Oh Dear`
2. Install it, then restart Home Assistant
3. In the HA UI, go to `Settings -> Devices & services`, click `Add integration` and search for `Oh Dear`

On Home Assistant versions before 2026.11, [install HACS](https://hacs.xyz/docs/use/) first and search for `Oh Dear` there.

### Manual

1. Using the tool of choice open the directory (folder) for your HA configuration (where you find `configuration.yaml`)
2. If you do not have a `custom_components` directory there, you need to create it
3. Add the `ohdear` directory and its contents from this repository to the `custom_components` directory in your Home
   Assistant configuration directory
4. Restart Home Assistant
5. In the HA UI, go to `Settings -> Devices & services`, click `Add integration` and search for `Oh Dear`

### Dependencies

This component relies on my [`ohdear-sdk` Python package](https://github.com/owenvoke/ohdear-python-sdk), an unofficial
client for the Oh Dear API.

## Usage

This can be configured fully via the Integrations interface. Click the following link to add an Oh Dear account.

[![Add Integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start?domain=ohdear)

You'll need an API token from Oh Dear, you can [generate one here](https://ohdear.app/user/api-tokens). After entering
it, choose which of the account's sites to monitor. To add more sites later, use "Add site" on the integration's page.

Each site appears as a device with the entities above. Entities for checks you add to a site in Oh Dear appear
automatically. If a site is deleted in Oh Dear, a repair appears that removes it from Home Assistant.

The "Scan interval" can also be configured, this defaults to polling the API every 5 minutes. Certificate expiry,
domain expiry and uptime are fetched hourly.

### Actions

| Action                     | Description                                                                                                  |
|:---------------------------|:-------------------------------------------------------------------------------------------------------------|
| `ohdear.start_maintenance` | Start a maintenance period for a site, with an optional `duration` (Oh Dear's default is 1 hour) and `name`. |
| `ohdear.stop_maintenance`  | Stop a site's current maintenance period.                                                                    |

For example, to pause notifications while deploying:

```yaml
action: ohdear.start_maintenance
data:
  device_id: 0123456789abcdef0123456789abcdef
  duration:
    minutes: 30
  name: Deploy
```

## Change log

Please see [GitHub Releases][link-releases] for more information on what has changed recently.

## Security

If you discover any security related issues, please email security@voke.dev instead of using the issue tracker.

## Credits

- [Owen Voke][link-author]
- [All Contributors][link-contributors]

## License

The MIT License (MIT). Please see [License File](LICENSE.md) for more information.

## Treeware

You're free to use this package, but if it makes it to your production environment please consider buying the world a tree.

It’s now common knowledge that one of the best tools to tackle the climate crisis and keep our temperatures from rising above 1.5C is to plant trees. If you support this package and contribute to the Treeware forest you’ll be creating employment for local families and restoring wildlife habitats.

You can buy trees [here][link-treeware-gifting].

Read more about Treeware at [treeware.earth][link-treeware].

[ico-version]: https://img.shields.io/github/v/release/owenvoke/hass-ohdear.svg?style=flat-square&sort=semver
[ico-license]: https://img.shields.io/badge/license-MIT-brightgreen.svg?style=flat-square
[ico-github-actions]: https://img.shields.io/github/actions/workflow/status/owenvoke/hass-ohdear/tests.yml?branch=main&style=flat-square
[ico-treeware-gifting]: https://img.shields.io/badge/Treeware-%F0%9F%8C%B3-lightgreen?style=flat-square

[link-releases]: https://github.com/owenvoke/hass-ohdear/releases
[link-github-actions]: https://github.com/owenvoke/hass-ohdear/actions
[link-treeware]: https://treeware.earth
[link-treeware-gifting]: https://ecologi.com/owenvoke?gift-trees
[link-author]: https://github.com/owenvoke
[link-contributors]: ../../contributors
