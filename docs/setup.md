# Using real accounts

Start with a test account and a test board. Credentials stay outside the repository.

## Google Drive

1. In the Google Cloud console, create a project and enable the Google Drive API.
2. Configure the OAuth consent screen and add yourself as a test user.
3. Create an OAuth client of type **Desktop app** and download its JSON file to a folder outside this repository.
4. Sign in:

```bash
pip install -e '.[google]'
acac login --client-secret ~/secrets/client.json
```

The tool asks only for the `drive.file` scope, which covers the files it creates and nothing else in the account. The token is saved under `~/.config/acac/`, readable only by you.

Keep using the same OAuth client. Drive shows the stored hashes only to the client that wrote them, so another client would not recognise the workspace.

## Trello

Create an API key and a token with read and write access, then:

```bash
export TRELLO_API_KEY=...
export TRELLO_TOKEN=...
```

A Trello token covers every board of its user, so set a short expiry. The tool changes only the board it created.

## Apply

```bash
acac plan  --backend live
acac apply --backend live
```

Then share the root folder and the board with the other people by hand. The tool never does this.

## Private memory

Each person runs this with their own Google account:

```bash
acac login --client-secret ~/secrets/client.json --scope private:alex
acac apply --backend live --scope private:alex
```
