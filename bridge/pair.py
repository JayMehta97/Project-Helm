"""Pair a phone with Helm, or manage paired devices. Run on the Mac:

  ./helm pair            show a one-time pairing code (valid 2 minutes)
  ./helm pair list       list paired devices
  ./helm pair revoke ID  cut a device off
"""
import sys

from bridge import devices, tailnet


def main(argv):
    if argv[:1] == ["list"]:
        for d in devices.list_devices():
            print(d)
        return
    if argv[:1] == ["revoke"] and len(argv) == 2:
        print("revoked" if devices.revoke(argv[1]) else "no such device")
        return
    try:
        host = tailnet.me()[1]
    except tailnet.TailscaleError as e:
        sys.exit(str(e))
    code = devices.new_pairing_code()
    print(f"\n  Pairing code:   {code}\n")
    print(f"  Open Helm from your Home Screen (https://{host}), type this code within 2 minutes, then tap Pair.")
    print("  It works once; 5 wrong tries cancel it.\n")


if __name__ == "__main__":
    main(sys.argv[1:])
