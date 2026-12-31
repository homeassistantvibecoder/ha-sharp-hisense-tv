# Sharp TV (made by Hisense) for Home Assistant

Controls older Sharp smart TVs that Hisense built (around 2017), over your home network. No cloud, no account, no pairing.

The usual Hisense add-ins connect to port 36669 (MQTT) on the TV. On these Sharp TVs that port is closed. This one uses the
TV's older phone-remote protocol (UDP) and DLNA instead.

## What you get

- A **media player**: on, off (see below), volume and mute, and whether the TV is on
- A **remote** that sends the TV's own button names, such as `KEY_UP`, `KEY_OK`, `KEY_RETURNS` (back), `KEY_HOME`, `KEY_SOURCES`

```yaml
action: remote.send_command
target:
  entity_id: remote.sharp_tv
data:
  command: KEY_HOME
```

## Will it work with my TV?

It has been used with **one** TV: a 55" Sharp with service code HU55N3070UW, on Home Assistant 2026.12. Others are a guess.
A good sign is that this page opens in a browser while the TV is on (use your TV's address):

`http://TV-ADDRESS:38400/MediaServer/rendererdevicedesc.xml`

On that TV, turning on, on/off status and mute were checked. The other buttons use the same messages, but not every one was tried.

## Install

1. In HACS, open the menu, choose **Custom repositories**, and add `https://github.com/homeassistantvibecoder/ha-sharp-hisense-tv` as an **Integration**.
   Or copy `custom_components/sharp_tv` into your `custom_components` folder.
2. Restart Home Assistant.
3. Turn the TV on, then go to **Settings > Devices & services > Add integration > Sharp TV**.
4. Enter the TV's IP address and wireless MAC address. Both are on the TV, on its Support page in Settings.

To turn the TV **on** from Home Assistant, enable **Settings > Network > Wake on Wireless Network** on the TV.

## Turning the TV off needs your own script

The TV confirms every power button sent over Wi-Fi and then ignores it. So **off** runs a script that you make, named after the
TV: for a TV called "Sharp TV" that is `script.sharp_tv_turn_off`. It can use an infrared blaster, a streaming stick that
controls the TV over HDMI, or a voice assistant routine.

If your script presses a power *toggle*, that's fine: it only runs while the TV is on. It is tried a second time only if the TV
is still on 15 seconds later.

## Good to know

- Badly formed messages are reported to hang the TV's remote service until it's unplugged. Keep the messages in `tv.py` as they are.
- The TV has no password on this protocol: anything on your home network can press its buttons. That is how the TV was made.
- Shared as is, by a hobbyist with one of these TVs. Reports from other models are welcome.

## Tests

`python3 tests/test_tv.py` and `python3 tests/test_power.py` run against a pretend TV. They need Linux and nothing else.

## Thanks

The remote protocol was worked out by [BVMiko/hisense-udp](https://github.com/BVMiko/hisense-udp) (MIT). Built with help from Claude Code.
Not made or supported by Sharp or Hisense.
