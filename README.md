# Geyser Roster

Geyser Roster plans fair hot water slots for people who share one geyser on cold winter mornings..

Live app: https://winterhacks-nl5yde.amplify.app

## The problem

In a hostel or a shared flat, many people need hot water at the same time before class or work. The tank runs out, the last people get cold water, and nobody knows when their turn is. Geyser Roster gives everyone a slot and makes sure the tank has enough hot water for each person.

## How it works

1. One person sets up the geyser. They pick its size and the time it switches on. The app gives them a join code.
2. Everyone else joins with the code. Each person enters the time they must be done by.
3. Every night at 9pm, the app plans the next morning. It fetches the morning temperature and builds a roster for every group.
4. In the morning, each person taps "I'm in" when they start and "Done" when they finish. Every phone updates within seconds.
5. When the last person taps Done, the morning is closed. The recorded times are used to plan the next day.

## Main features

- **Tank aware scheduling.** The planner tracks how much hot water is left. It waits for the tank to reheat before the next person starts, so nobody starts a shower they cannot finish.
- **Learned shower times.** For the first 7 days everyone gets 15 minutes. After that, a small regression model predicts each person's shower length. It uses the day of the week, the morning temperature and the trend over time.
- **Fair queue order.** People who finish within their slot move up the queue. People who run over move down. A higher place in the queue is only given when it does not make anyone else late.
- **Private nudges.** People who usually take more than 15 minutes see how much sooner others would get hot water if they cut down. They also get a practical winter tip. People who cut down get a short note of thanks.
- **Automatic planning and closing.** EventBridge plans each morning at 9pm. A morning closes on its own when everyone is done, or before the next plan if someone forgot to tap.
- **Installable app.** The web app is a PWA and can be added to a phone's home screen.

## Architecture

```
Phone browser (HTML, CSS, JS)  ->  AWS Amplify Hosting (static files)
        |
        v
Lambda function URL  ->  AWS Lambda (Python)  ->  Amazon DynamoDB (4 tables)
                              ^       |
EventBridge Scheduler --------+       +->  Open-Meteo (temperature forecast)
(every night at 9pm IST)
```

| Service | Use |
|---|---|
| AWS Amplify Hosting | Serves the web app over HTTPS and redeploys on every push |
| AWS Lambda with a function URL | One Python function that handles every API request and the nightly job |
| Amazon DynamoDB | Tables for groups, members, shower history and daily rosters |
| Amazon EventBridge Scheduler | Starts the nightly planning job at 9pm India time |
| Open-Meteo | Free weather API used for the morning temperature |

The function URL only accepts browser requests from the Amplify site (CORS).

## Repository layout

| Path | Contents |
|---|---|
| `core/` | Scheduling, prediction model, queue priority, nudges, weather and DynamoDB access |
| `api/handler.py` | The Lambda entry point. It routes API requests and runs the nightly job. |
| `web/` | The web app. It is plain HTML, CSS and JavaScript with no build step. |
| `tests/` | Automated tests, a local server, and scripts for demos |
| `customHttp.yml` | Amplify headers so browsers always load the latest files |

## Running locally

The project needs Python 3.13. The tests and the local server do not need AWS.

Run the tests:

```bash
python3 -m unittest discover tests -v
```

Run the app locally with an in-memory database and a demo group:

```bash
python3 -m tests.local_server --demo
```

Then open http://localhost:8787 or one of the demo links it prints.

## Deploying

1. Create the four DynamoDB tables in `ap-south-1`: `GeyserRoster-Groups`, `GeyserRoster-Members`, `GeyserRoster-Showers` and `GeyserRoster-Rosters`.
2. Zip `api/` and `core/` and create a Python 3.13 Lambda function with the handler `api.handler.lambda_handler`. Its role needs read and write access to the four tables.
3. Add a function URL with CORS set to the Amplify site.
4. Put the function URL in `web/js/config.js`.
5. Connect the repository to Amplify Hosting with `web` as the output folder. There is nothing to build.
6. Create an EventBridge Scheduler schedule with `cron(0 21 * * ? *)` in `Asia/Kolkata`. It should invoke the Lambda with `{"task": "plan_tomorrow"}`.

## Demo

These scripts run on your own machine against the live backend.

```bash
python3 -m tests.seed_demo --reset --switch-on 06:00
python3 -m tests.play_morning --shower-seconds 6
```

The first command creates the group `GEY-DEMO` with five residents and 10 days of shower history. The second plays their morning taps on a fast clock. Open the app with `?demo&code=GEY-DEMO&as=Rahul` to view it as one resident. Demo links refresh every 3 seconds.

## Known limitations

- There is no login. A group code and a name are enough to act as that person.
- The API sends the whole group's nudges, and the app shows each person only their own.
