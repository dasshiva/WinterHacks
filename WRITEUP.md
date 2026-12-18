# Geyser Roster

**Fair hot water on cold winter mornings**

Shivashish Das. Built solo for the We Make Devs Winter Hacks hackathon, December 2026.

Live app: https://winterhacks-nl5yde.amplify.app
Ten day timelapse: https://winterhacks-nl5yde.amplify.app/timelapse/
Source code: https://github.com/dasshiva/WinterHacks

## 1. Summary

Geyser Roster plans fair hot water slots for people who share one geyser. It is built for hostels, paying guest flats and large families, where many people need a hot shower in the same hour on cold mornings.

The app models the geyser itself. It knows how much hot water the tank holds and how fast it reheats. It gives each person a slot that ends before their own deadline, and it only starts a slot when there is enough hot water for the whole shower.

After a seven day warm-up, a small regression model learns how long each person really takes. It looks at the day of the week, the morning temperature and each person's trend. People who stay within their slot move up the queue. People who usually take long showers see privately what that costs everyone else.

The whole system runs on AWS. The web app is hosted on Amplify. One Lambda function serves the API through a function URL. DynamoDB stores the data. EventBridge Scheduler plans every group's next morning at 9pm, using a weather forecast for the next day.

## 2. The problem

Winter in North India is cold. Morning temperatures in December regularly fall below 10°C, and in many places below 5°C. On these mornings a hot shower before class or work matters a lot.

Most hostels and shared flats in India heat water with an electric storage geyser. A typical geyser holds 15 to 35 litres. That is enough for one or two people. It then needs 20 to 40 minutes to heat a cold tank again.

When ten or twelve people share one geyser, three problems appear every morning.

1. **Somebody gets cold water.** The first few people use up the tank. The next person starts a shower that turns cold halfway through.
2. **Nobody knows when their turn is.** People wait outside the bathroom, check repeatedly, or wake up much earlier than they need to.
3. **Long showers affect everyone.** One person taking 25 minutes can push three other people past the time they need to leave.

These problems are small on any single morning. Over a whole winter they cost sleep, cause arguments and make people late. They also hit hardest on the coldest days, when showers are longest and the geyser is under the most pressure.

Geyser Roster turns this shared problem into a simple plan that everyone can see.

## 3. How it works for the people using it

### Setting up

One person sets up the geyser. They give the group a name, choose the geyser size (15, 25 or 35 litres) and set the time it switches on. They can also share their location, which is used only for the weather forecast. The app then shows a join code such as `GEY-K7Q2`.

Everyone else opens the app, enters the code and their name, and sets the time they must be done showering by. There are no accounts or passwords. The app is a Progressive Web App, so it can be added to the home screen and opened like a normal app.

### Every evening

At 9pm the app plans the next morning for every group. Each person sees a card with their slot, for example "Tomorrow your slot is 06:33 to 06:54", along with the forecast temperature. They can set their alarm from that.

### Every morning

The Today screen shows a countdown to the person's slot. When it is their turn they tap **I'm in**. A timer counts down their slot and turns red if they run over. When they finish they tap **Done**. Every other phone in the group updates within seconds and shows who is in, who is done and how long each person took.

When the last person taps Done, the morning closes by itself. Nobody has to press a button to finish the day.

## 4. Scheduling around the geyser

The core of the project is the scheduler in `core/roster.py`. It takes the geyser settings and the list of people, and it produces the morning's roster.

### The tank model

A geyser is described by two numbers:

- **Tank minutes:** how many minutes of shower a full tank gives.
- **Full heat minutes:** how long a cold tank takes to heat fully.

From these the scheduler gets a heating rate. For a 25 minute tank that heats in 30 minutes, the geyser adds about 0.83 minutes of hot water every minute. The tank starts cold when the geyser is switched on. It keeps heating while someone is showering, and a shower uses one minute of hot water per minute.

The main rule is simple. **A person only starts when the tank holds enough hot water for their whole shower.** If it does not, the scheduler adds a heating gap and waits. This is why the roster shows lines such as "heating 11 min" between slots. Nobody is ever sent into a shower that would turn cold.

If a person's usual shower is longer than a full tank, the scheduler cannot satisfy them and marks them as too long. The app tells them so instead of giving them a slot that would fail.

### Deadlines and order

Each person has a done-by time. The scheduler first works out how many people would be late if it simply served whoever must be done earliest. This is the earliest deadline first order, and it is a good baseline for avoiding lateness.

It then builds the roster one slot at a time. At each step it tries people in order of queue priority and picks the first person whose turn would not make more people late than the baseline. In other words, a person with a good record can be moved earlier, but never at the cost of someone else missing their class or bus. There is a test that checks this rule directly.

## 5. Learning how long people really take

Everybody says they take ten minutes. Many people take much longer. The app therefore measures real shower times and learns from them.

### The warm-up week

For the first seven days that a person has recorded showers, they get the default slot of 15 minutes. The app records the real time from their "I'm in" and "Done" taps. Seven days is enough to see weekdays and a weekend, and short enough that the app becomes useful quickly.

### The model

From day eight, each person gets their own model in `core/predictor.py`. It is a ridge regression, which is linear regression with a small penalty that keeps it stable when there are only a few data points. It uses three inputs:

| Input | Why it matters |
|---|---|
| Weekend or weekday | Many people take longer showers on Saturday and Sunday |
| Morning temperature | People stay in longer when it is cold |
| Day index | Picks up a trend, for example someone who is getting faster |

The inputs are standardised so the penalty treats them equally. The model is retrained every morning on the person's full history, so new showers count straight away. It is written in plain Python with no numerical libraries, which keeps the Lambda package small.

Two safety limits keep predictions sensible. A prediction never goes far outside what the person has actually done (between 0.75 and 1.25 times their shortest and longest showers), and it always stays between 3 and 60 minutes. The final value is rounded up to a whole minute.

### Explaining a prediction

A prediction can be broken into parts. Each slot equals the person's usual time, plus a weekend effect, plus a weather effect, plus a trend, rounded up. For example, on a Saturday in the simulation the model gave Kabir 21 minutes:

| Part | Minutes |
|---|---|
| Usual time | 14.1 |
| Weekend effect | +6.9 |
| Weather effect | +0.8 |
| Trend | -1.3 |
| **Slot (rounded up)** | **21** |

Kabir took exactly 21 minutes that morning. The `explain()` function produces this breakdown and is tested to give exactly the same minutes as the real prediction.

### How well it works

The project includes a ten day simulation with five residents who each have a realistic habit. Priya is quick, Rahul always takes about 20 minutes, Kabir takes longer at weekends, Neha takes longer when it is cold, and Aman gets faster every day. The simulation runs the real scheduler, model and queue code.

During the warm-up week, the default slot missed people's real shower times by **4.2 minutes** on average. Once the model took over, the average miss fell to **0.7 minutes**. The timelapse page shows this happening day by day.

## 6. Fair queue order

Every person has a score that decides their place in the queue. The score is measured against the person's own slot, so it rewards reliability.

- Finishing early earns 1 point per minute saved, up to 5 points a day.
- Running over costs 2 points per minute, up to 10 points a day. Overruns cost double because they eat into the next person's hot water.
- Every score fades by 10 percent each day. One bad morning is not held against someone for the rest of the winter.

A higher score moves a person earlier in the queue, which also means a hotter tank, but only when that does not make anyone else late. The score itself is hidden in the app, because a large negative number on someone's screen looked unfriendly. The app shows the effect instead: queue position, and a short reason such as "yesterday: 2 min early".

## 7. Private nudges

Some people take long showers even when they finish within their predicted slot. The queue cannot fix that, because they are being reliable. Geyser Roster handles it with private nudges, shown only to that person and only after the warm-up week.

- **Impact.** If a person's slot is over 15 minutes, the app plans the same morning again as if they took 15. It then tells them what would change, for example: "At 15 min, Aman and Rahul would get hot water up to 18 min sooner. That's 35 min of hot water saved a week." This uses the real scheduler, so the numbers are real.
- **Winter tip.** A practical tip that changes daily, such as filling a bucket first or keeping the bathroom door shut so the room stays warm.
- **Praise.** When someone who used to take long showers cuts down by two minutes or more, the app thanks them.

Nudges are meant to inform. Nobody else in the group sees them.

## 8. Running by itself

The app is designed so that nobody has to run it.

**Closing a morning.** When the last person on the roster taps Done, the morning closes. Each person's taps become a shower time, their history is saved and their score is updated. If somebody forgets to tap, the morning is closed just before the next one is planned. Anyone who did not tap both "in" and "Done" counts as having skipped.

**Planning the next morning.** An EventBridge Scheduler rule runs every night at 9pm India time. It calls the Lambda function, which goes through every group and does three things:

1. It fetches the forecast temperature for 7am the next morning from Open-Meteo, a free weather service. Groups that shared a location get their own forecast. Other groups use New Delhi. If the forecast cannot be fetched, the app uses 10°C, so planning never fails because of the weather.
2. It closes any earlier morning that is still open.
3. It plans the next morning and saves the roster and the nudges.

Groups without members are skipped before the weather request. One group failing never stops the others. The job logs a single summary line, which makes it easy to check in CloudWatch.

## 9. Architecture

![Architecture diagram](docs/architecture.svg)

| Service | What it does |
|---|---|
| AWS Amplify Hosting | Serves the web app over HTTPS and redeploys on every push to GitHub |
| AWS Lambda with a function URL | One Python 3.13 function that handles every API request and the nightly job |
| Amazon DynamoDB | Stores groups, members, shower history and daily rosters |
| Amazon EventBridge Scheduler | Starts the nightly planning job at 9pm India time |
| Amazon CloudWatch Logs | Keeps the Lambda logs, including the nightly summary |
| Open-Meteo | Supplies the morning temperature forecast |

### Data model

The data lives in four DynamoDB tables with on-demand billing. Each table's keys match the way the app reads it, so every read is a direct lookup or a single query.

| Table | Keys | Contents |
|---|---|---|
| Groups | groupId | Name, geyser settings, optional location. The groupId is also the join code. |
| Members | groupId, memberId | Name, done-by time, queue score |
| Showers | memberId, date | Minutes taken, temperature, slot given, default or model |
| Rosters | groupId, date | The planned roster, slots, nudges, taps and whether the morning is closed |

Taps are stored as small separate fields on the roster item, so two people tapping at the same moment never overwrite each other.

### API

The Lambda function routes requests by path. It validates every input and returns plain error messages, such as "doneBy must be HH:MM". Unexpected errors return a general message and the details go to CloudWatch.

| Route | Purpose |
|---|---|
| POST /groups | Create a group and return its join code |
| GET /groups/{code} | Group settings and members |
| POST /groups/{code}/members | Join a group |
| POST /groups/{code}/plan | Plan a morning by hand (used for new groups) |
| GET /groups/{code}/roster | Read a morning's roster |
| POST /groups/{code}/roster/tap | Record an "in" or "Done" tap |

### Security choices

- The Lambda role can only read and write the four Geyser Roster tables.
- The scheduler role can only invoke this one function.
- The function URL only answers browser requests from the Amplify site, using CORS.
- Locations are rounded to about one kilometre on the phone before they are sent.
- The app never holds AWS keys. Every request goes through the Lambda's checks.

## 10. The web app

The web app is plain HTML, CSS and JavaScript with no framework and no build step. It has five screens: Welcome, Create, Join, Today and Settings. All text from other users is inserted as plain text, so a name cannot inject anything into the page.

It is a Progressive Web App. It has a manifest, icons for Android and iPhone, and a service worker. The service worker always asks the network first and uses its stored copy only when offline. It never touches API calls, so roster data is always live. Settings shows an install button where the browser supports it and hides it once the app is installed.

The app refreshes every 30 seconds and whenever it comes back to the foreground. It only redraws when the data has changed, so nothing the user is typing gets wiped.

## 11. Testing and demo tools

The project has 84 automated tests that run in well under a second with no AWS and no network. They cover:

- the tank model, deadlines and queue priority,
- the warm-up rule, the model's learning and its safety limits,
- the explanation breakdown,
- the scoring rules and nudges,
- every API route, including bad input and error handling,
- automatic closing and the nightly job, with a fake weather service.

A small in-memory version of the data store lets the real Lambda code run locally. Separate scripts check the real DynamoDB tables and the live API.

Three tools support the demo:

- `seed_demo` creates a demo group with five residents and ten days of history, so every feature is visible straight away.
- `play_morning` plays the residents' taps on a fast clock against the live backend.
- The timelapse page plays ten simulated mornings from the real code. It shows the roster, the queue moving, slots against real times, the prediction breakdown and the accuracy figures.

## 12. Design decisions

**One Lambda behind a function URL.** One function with a small router was faster to build and debug alone than many functions. A function URL needs no extra service in front of it.

**Plain JavaScript.** The app is small. Without a framework there was nothing to install or build, and Amplify only has to copy the files.

**Polling instead of live connections.** Refreshing every few seconds is simple and reliable at this scale. It works on any phone and needs no extra infrastructure.

**No login.** A group code and a name are enough to join. This removes the biggest barrier to a whole hostel floor trying the app.

**A model per person.** Each person has different habits, and a small model per person can be explained in one line. A single large model would be harder to trust.

## 13. Challenges along the way

**Recording a shower once.** The first version updated scores on every Done tap. That would have faded everyone's score several times a morning. The fix was to record taps first and close the whole morning in one step, either on the last tap or before the next plan.

**Stale code after deploys.** Amplify's default caching let browsers keep running old JavaScript for a long time after a new deploy. The service worker never registered because the old code did not include it. A small headers file now tells browsers to check for a new version every time, and the service worker does the same.

**Showing the effect of long showers fairly.** A simple message such as "please shower faster" is easy to ignore. Running the real scheduler again with a 15 minute slot gives concrete numbers about real people, which is far more persuasive.

**Building alone in two days.** The project was built in small steps. Each part was written, tested and checked before the next one started. The scheduler and model were tested locally before any AWS service existed.

## 14. Limitations and next steps

**Current limitations**

- There is no login. Anyone with the group code can act as any member of that group.
- The API sends the whole group's nudges. The app shows each person only their own.

**Next steps**

- Sign in with Amazon Cognito, so each member is tied to their own phone.
- Filter nudges on the server so each person only receives their own.
- Track room heaters along with the geyser, so a hostel floor does not trip its fuse on the coldest nights.
- Recognise patterns such as "long showers only at weekends" when deciding whom to thank.

## 15. Conclusion

Geyser Roster takes a small, daily winter problem and solves it with a clear plan. It follows the physics of the geyser, it learns real habits and explains its predictions, and it encourages shorter showers privately. It runs on a few low-cost AWS services and looks after itself every night.

The result is a calmer morning for everyone on the floor, and a hot shower for the last person in the queue.
