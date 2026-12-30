<!--
title: 'Serverless Framework Python Flask API on AWS'
description: 'This template demonstrates how to develop and deploy a simple Python Flask API running on AWS Lambda using the Serverless Framework.'
layout: Doc
framework: v4
platform: AWS
language: Python
priority: 2
authorLink: 'https://github.com/serverless'
authorName: 'Serverless, Inc.'
authorAvatar: 'https://avatars1.githubusercontent.com/u/13742415?s=200&v=4'
-->

# Serverless Framework Python Flask API on AWS

This template demonstrates how to develop and deploy a simple Python Flask API service running on AWS Lambda using the Serverless Framework.

This template configures a single function, `api`, which is responsible for handling all incoming requests thanks to configured `http` events. To learn more about `http` event configuration options, please refer to [http event docs](https://www.serverless.com/framework/docs/providers/aws/events/apigateway/). As the events are configured in a way to accept all incoming requests, `Flask` framework is responsible for routing and handling requests internall y. The implementation takes advantage of `serverless-wsgi`, which allows you to wrap WSGI applications such as Flask apps. To learn more about `serverless-wsgi`, please refer to corresponding [GitHub repository](https://github.com/logandk/serverless-wsgi). Additionally, dependencies from the `requirements.txt` file are bundled by the Framework's built-in Python requirements packaging, configured under `custom.pythonRequirements` in `serverless.yml` — no separate plugin is needed.

## Usage

### Deployment

Serverless Framework requires an account. If you haven't signed in yet, log in with:

```
serverless login
```

install dependencies with:

```
npm install
```

and

```
pip install -r requirements.txt
```

and then perform deployment with your AWS profile and your own stage (`serverless.yml` names no profile, so CI can use its OIDC role):

```
export AWS_PROFILE=AdministratorAccess-891377214100
serverless deploy --stage <your-name>
```

Run it with the project virtual environment deactivated: the packager calls `python3.12 -m pip`, and the uv-created `.venv` has no pip.

Name personal test stages `sandbox-<your-name>`, so their tables start with `oracle-sandbox-`.

### Environment variables

`serverless.yml` defines all the Lambda variables. A deploy replaces the whole set, so never add one by hand in the console. The values that are not in the repository come from SSM Parameter Store and must exist before deploying a stage:

| Parameter | Type |
|---|---|
| `/oracle/<stage>/notion-client-id` | `String` |
| `/oracle/<stage>/notion-client-secret` | `SecureString` |
| `/oracle/<stage>/notion-redirect-uri` | `String` |
| `/oracle/<stage>/frontend-url` | `String` |
| `/oracle/<stage>/openai-api-key` | `SecureString` |

In dev, `notion-redirect-uri` and `frontend-url` use the CloudFront domain shared with the frontend: `https://d3fg3ugbcqvkxj.cloudfront.net/api/auth/notion/callback` (it must also be registered in the Notion integration) and `https://d3fg3ugbcqvkxj.cloudfront.net`. A new value reaches the Lambda on the next deploy.

`SESSIONS_TABLE_NAME` (`oracle-<stage>-sessions`) and `STRUCTURES_TABLE_NAME` (`oracle-<stage>-structures`, the confirmed PARA structure of each user) are the DynamoDB tables of the stage, created by the same stack. Removing the stack keeps the tables.

### Continuous deployment

`.github/workflows/deploy-dev.yml` runs the tests and deploys the `dev` stage on every push to `develop`. It needs:

- the repository variable `AWS_DEPLOY_ROLE_ARN`: an IAM role that trusts GitHub OIDC for `repo:ajimenez78/oracle:ref:refs/heads/develop`;
- the repository secret `SERVERLESS_ACCESS_KEY`: an Access Key of the `moeve` org (app.serverless.com, Settings > Access Keys).

After running deploy, you should see output similar to:

```
Deploying "aws-python-flask-api" to stage "dev" (us-east-1)

Using Python specified in "runtime": python3.14

Packaging Python WSGI handler...

✔ Service deployed to stack aws-python-flask-api-dev (104s)

endpoints:
  ANY - https://xxxxxxxxxe.execute-api.us-east-1.amazonaws.com/dev/
  ANY - https://xxxxxxxxxx.execute-api.us-east-1.amazonaws.com/dev/{proxy+}
functions:
  api: aws-python-flask-api-dev-api (41 MB)

```

_Note_: In current form, after deployment, your API is public and can be invoked by anyone. For production deployments, you might want to configure an authorizer. For details on how to do that, refer to [http event docs](https://www.serverless.com/framework/docs/providers/aws/events/apigateway/).

### Packaging

Lambda dependencies come **only** from `requirements.txt`. The repo's `pyproject.toml`/`uv.lock` describe the local app (gradio, langchain, chromadb, ...) and are deliberately ignored (`useUv: false`, `usePoetry: false` under `custom.pythonRequirements`). If you add an import to the Lambda code, add the package to `requirements.txt`.

Before deploying, build the package and check its size (Lambda rejects packages over 250 MB unzipped):

```
serverless package
unzip -l .serverless/oracle.zip | tail -1
```

### Invocation

After successful deployment, you can call the created application via HTTP:

```
curl https://xxxxxxx.execute-api.us-east-1.amazonaws.com/dev/api/health
```

Which should result in the following response:

```json
{ "status": "ok" }
```

The other endpoints are described in [`openapi.yaml`](openapi.yaml).

### Local development

Thanks to capabilities of `serverless-wsgi`, it is also possible to run your application locally, however, in order to do that, you will need to first install `werkzeug` dependency, as well as all other dependencies listed in `requirements.txt`. It is recommended to use a dedicated virtual environment for that purpose. You can install all needed dependencies with the following commands:

```
pip install werkzeug
pip install -r requirements.txt
```

At this point, you can run your application locally with the following command:

```
serverless wsgi serve
```

For additional local development capabilities of `serverless-wsgi` plugin, please refer to corresponding [GitHub repository](https://github.com/logandk/serverless-wsgi).

#### Run locally with serverless-offline

`serverless wsgi serve` runs Flask directly. To run the app through the same Lambda handler and API Gateway routes used in AWS, use `serverless-offline` instead.

Install the Node plugins, then activate a virtual environment that has the Lambda dependencies installed. `serverless-offline` runs the handler with the `python3` of the active virtual environment:

```
npm install
source .venv/bin/activate
pip install -r requirements.txt
```

Start the emulated API Gateway with:

```
serverless offline start
```

Check that it works by calling the health endpoint:

```
curl http://localhost:3000/dev/api/health
```

Which should result in the following response:

```json
{ "status": "ok" }
```

_Note_: use `serverless offline start`, not `serverless offline`. Only the `start` form generates the `wsgi_handler.py` shim that `serverless-wsgi` needs, so with bare `serverless offline` every request fails with `ModuleNotFoundError: No module named 'wsgi_handler'`.

Stop the server with `Ctrl+C`. This leaves the generated `wsgi_handler.py`, `serverless_wsgi.py` and `.serverless-wsgi` files in the project root, because `serverless-offline` exits before `serverless-wsgi` can clean up. Remove them after stopping, and don't commit them:

```
serverless wsgi clean
```
