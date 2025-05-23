#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""
import os
import sys
import dotenv
import pymysql
pymysql.install_as_MySQLdb()


def main():
    """Skypilot Setup"""
    # TODO: Move to module in the future
    print("Define the paths to Cloud credentials files")
    credentials_paths = [os.path.expanduser('~/.aws/credentials'),
                        os.path.expanduser('~/.azure/msal_token_cache.json'),
                        os.path.expanduser('~/.azure/azureProfile.json'),
                        os.path.expanduser('~/.azure/clouds.config'),
                        os.path.expanduser('~/.azure/config')]
    for credentials_path in credentials_paths:
        # Check if the credentials file exists
        if not os.path.exists(credentials_path):
            # Create the directory if it doesn't exist
            os.makedirs(os.path.dirname(credentials_path), exist_ok=True)
            # Create the credentials file and write a default structure
            with open(credentials_path, 'w') as credentials_file:
                credentials_file.write('\n')
            print(f" - Created {credentials_path} with nothing in it.")
        else:
            print(f" - {credentials_path} already exists, doing nothing.")

    """Run administrative tasks."""
    dotenv.load_dotenv()

    # why?
    print(os.environ.get("AUTH0_AUDIENCE"))

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "adviser_cloud_proxy.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
