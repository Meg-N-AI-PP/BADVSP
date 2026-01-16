# BA Assistant Dataverse App

I need a python window app with clean and beautiful UI for BA Assistant.

Phase 1:
BA will use the app to input an excel file or random text about tables, the agent will take these information than convert to real Dataverse table.

Flows:
- BA send information (text/file), BA will config for:
    - publisher id
    - solution id
    - environment id (hidden/security)
    - client id (hidden/security)
    - secret (hidden/security)
- The agent send table and field structure overview and need approve for BA for creation
- BA approve then agent will create the table and send response or error to BA so BA can use to send to an IT guy
- end flow

----------Additional
use langchain for agents
use open ai model for agents (use gpt-5.2)

response should: clean, profressional, positive and emoji icon