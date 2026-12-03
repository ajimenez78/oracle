"""Entry point of the API.

serverless-wsgi loads the `app` object of this module in Lambda (see
`custom.wsgi.app` in serverless.yml), and `flask --app app run` uses it locally.
All the code lives in the `oracle_api` package.
"""

from oracle_api import create_app

app = create_app()
