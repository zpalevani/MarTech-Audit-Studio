"""Check usage or switch audits off: .venv\\Scripts\\python.exe -m audit_app.admin status"""

import argparse
import sys

from audit_app.quota import Quota, load_config


def main(argv=None, quota=None):
    parser = argparse.ArgumentParser(prog="python -m audit_app.admin")
    parser.add_argument("command", choices=("status", "stop", "start"),
                        help="stop is the kill switch; it works while the application is running")
    arguments = parser.parse_args(argv)
    quota = quota or Quota(load_config())

    if arguments.command != "status":
        quota.set_stopped(arguments.command == "stop")
    usage = quota.usage()
    print(f"Analyses: {'SWITCHED OFF' if quota.stopped() else 'on'}")
    print(f"Today (UTC): {usage['day_total']} of {quota.config['daily_limit']}; "
          f"this month: {usage['month_total']} of {quota.config['monthly_limit']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
