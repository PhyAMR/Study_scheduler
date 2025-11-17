# Study Scheduler

Automatically organize your study week based on your Google Calendar class schedule. The script reads your classes and all your busy times, then intelligently schedules study sessions in available slots.

## Features

- **Per-class review**: Schedules review time immediately after each class (or next available slot)
- **Practice problems**: 3-4 hours/week of problem-solving sessions
- **Spaced cumulative review**: 3-5 hours/week reviewing past material (last week + older topics)
- **Integrated review**: 1-2 hours/week of interleaved Pomodoro sessions
- **Smart scheduling**: Reads ALL your calendars to avoid conflicts
- **Buffer management**: 30-min buffer after classes/events, 15-min buffer after study sessions
- **Custom time windows**: Study only during specified hours (e.g., 9am-1pm and 4pm-8:30pm)
- **Automatic rescheduling**: If a task can't fit on a day, moves it to the next available day
- **Dry-run mode**: Preview schedule before creating events

## Setup

### 1. Install Dependencies

```bash
pip install google-auth google-auth-oauthlib google-auth-httplib2 google-api-python-client
```

### 2. Set Up Google Calendar API

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (or use existing)
3. Enable the **Google Calendar API**:
   - In the left sidebar, go to "APIs & Services" > "Library"
   - Search for "Google Calendar API" and enable it
4. Create OAuth 2.0 credentials:
   - Go to "APIs & Services" > "Credentials"
   - Click "Create Credentials" > "OAuth client ID"
   - Choose "Desktop app" as application type
   - Download the credentials JSON file
5. Save the credentials file:
   ```bash
   mkdir -p ~/.credentials
   mv ~/Downloads/client_secret_*.json ~/.credentials/credentials.json
   ```

### 3. Find Your Class Calendar ID

1. Open [Google Calendar](https://calendar.google.com)
2. Find your classes calendar in the left sidebar
3. Click the three dots next to it > "Settings and sharing"
4. Scroll down to "Integrate calendar"
5. Copy the **Calendar ID** (looks like: `abc123@group.calendar.google.com` or your email)

## Usage

### First Run - Interactive Configuration

On the first run, the script will create a configuration file by asking you about each class:

```bash
python study_scheduler.py --calendar "your-classes-calendar-id@group.calendar.google.com"
```

The script will:
1. Fetch all your classes from the calendar
2. Ask you for each class:
   - How many review sessions per week? (default: 1)
   - How many practice problem sessions per week? (default: 1)
3. Save all settings (including command-line arguments) to `~/.config/study_scheduler_config.json`
4. Run in dry-run mode to preview the schedule

**Note**: This is a dry run - it won't create any events yet.

### Subsequent Runs

After the first run, the script uses your saved configuration:

```bash
python study_scheduler.py --calendar "your-classes-calendar-id@group.calendar.google.com"
```

This will:
- Load your preferences from the config file
- Show all classes found
- Display all study sessions that would be created
- Use your saved time windows and settings
- **NOT** actually create any events (dry run)

### Create Events

Once you're happy with the schedule:

```bash
python study_scheduler.py --calendar "your-classes-calendar-id@group.calendar.google.com" --execute
```

### With Study Calendar (15-min buffer)

If you have an existing study calendar to avoid conflicts:

```bash
python study_scheduler.py \
  --calendar "classes@group.calendar.google.com" \
  --study-calendar "study@group.calendar.google.com" \
  --execute
```

### Custom Time Windows

Study only during specific hours (e.g., 8am-12pm and 3pm-9pm):

```bash
python study_scheduler.py \
  --calendar "your-calendar-id" \
  --time-windows "8-12,15-21" \
  --execute
```

Use decimals for half hours (e.g., 8:30pm = 20.5):

```bash
python study_scheduler.py \
  --calendar "your-calendar-id" \
  --time-windows "9-13,16-20.5" \
  --execute
```

### Schedule for a Specific Week

```bash
python study_scheduler.py --calendar "your-calendar-id" --week-start "2025-01-06" --execute
```

### Reconfiguring

To change your preferences, you have two options:

**Option 1: Edit the JSON file directly**
```bash
nano ~/.config/study_scheduler_config.json
```

**Option 2: Delete and recreate**
```bash
rm ~/.config/study_scheduler_config.json
python study_scheduler.py --calendar "your-calendar-id"
```

### Options

```
--calendar, -c           : (Required) Calendar ID containing your classes
--study-calendar, -s     : Calendar ID for existing study sessions (15 min buffer)
--execute, -e            : Actually create events (default is dry-run)
--week-start, -w         : Start date of week (YYYY-MM-DD), defaults to current week
--target-calendar, -t    : Calendar to create events in (default: primary)
--time-windows           : Study time windows "start-end,start-end" (default: "9-13,16-20.5")
                           Use decimals for minutes: 8.5 = 8:30am, 20.5 = 8:30pm
--review-ratio           : Review duration as ratio of class duration (default: 0.75)
--config                 : Path to config JSON file (default: ~/.config/study_scheduler_config.json)
```

**Note**: Command-line arguments override saved config values.

## How It Works

1. **Checks for configuration**:
   - Looks for `~/.config/study_scheduler_config.json`
   - If not found, creates it by asking for your preferences class-by-class
   - Saves all your settings (reviews/problems per class, time windows, etc.)
2. **Reads your class schedule** from the specified calendar
3. **Checks all your calendars** to find when you're busy
4. **Applies buffer times**:
   - 30-minute buffer after classes and regular events
   - 15-minute buffer after study sessions (if study calendar specified)
5. **Respects time windows** - only schedules during your preferred study hours
6. **Schedules study sessions** according to your preferences and evidence-based learning principles:
   - 📝 **Per-class reviews** immediately after classes (with 30-min buffer)
   - 🎯 **Practice problems** spread throughout the week
   - 🔄 **Spaced reviews** for retention (recent + older material)
   - 🔀 **Integrated reviews** with interleaved subjects
7. **Smart rescheduling** - if a session can't fit on the original day, moves it to the next available day
8. **Uses color coding**:
   - Cyan: Per-class reviews
   - Red: Practice problems
   - Blue: Spaced reviews
   - Green: Integrated reviews

## Study Strategy Breakdown

The script creates four types of study sessions:

### Per-Class Review (Configurable per class)
Each class can have multiple review sessions per week (configured in JSON):
- Rewrite digital notes
- Fill in gaps
- Active recall: Write 3-5 takeaways from memory
- Default: 1 review per class per week
- Duration: 75% of class length (configurable with `--review-ratio`)

### Practice Problems (Configurable per class)
Problem-solving sessions specific to each class:
- Attempt problems actively
- Check solutions
- Correct errors and understand mistakes
- Default: 1 session per class per week
- Duration: 1 hour per session

### Spaced Cumulative Review (3-5 hours/week)
Leverage the spacing effect (fills remaining time):
- Review last week's material
- Revisit older topics (1 month ago)
- Use flashcards/summary sheets
- Drill formulas, laws, key concepts

### Integrated Review (1-2 hours/week)
Interleaved learning sessions (fills remaining time):
- Pomodoro blocks (25-30 min)
- Switch between subjects
- Builds connections across topics

## Configuration File Format

The config file (`~/.config/study_scheduler_config.json`) looks like this:

```json
{
  "class_configs": {
    "Math 101": {
      "reviews_per_week": 2,
      "problems_per_week": 3
    },
    "Physics 201": {
      "reviews_per_week": 1,
      "problems_per_week": 2
    }
  },
  "global_settings": {
    "calendar_id": "your-calendar-id@group.calendar.google.com",
    "study_calendar_id": null,
    "target_calendar": "primary",
    "time_windows": "9-13,16-20.5",
    "review_ratio": 0.75
  }
}
```

### What the settings mean:

**Per-class settings:**
- `reviews_per_week`: Number of review sessions for this class (default: 1)
  - If class meets 3 times/week but you set 2 reviews, only first 2 occurrences get reviews
  - Set to 0 to skip reviews for a class
- `problems_per_week`: Number of practice problem sessions (default: 1)
  - Each session is 1 hour of focused problem-solving
  - Set to 0 to skip practice problems for a class

**Global settings:**
- `calendar_id`: Your classes calendar ID
- `study_calendar_id`: Optional calendar for existing study sessions
- `target_calendar`: Where to create new events (default: "primary")
- `time_windows`: When you want to study (e.g., "9-13,16-20.5" = 9am-1pm and 4pm-8:30pm)
- `review_ratio`: Review duration as fraction of class time (0.75 = 45min review for 1hr class)

You can edit this file directly to customize your schedule without re-running the interactive setup!

## Advanced Customization

Edit the script to adjust:
- **Session duration**: Modify `session_duration` variables
- **Working hours**: Change default time windows
- **Timezone**: Update timezone in `create_calendar_events()`
- **Color codes**: Change `colorId` values (1-11)

## Tips

1. **Run weekly**: Schedule your study time at the start of each week
2. **Clear old events**: Delete previous study events before generating new ones
3. **Adjust as needed**: The script finds available slots, but you can manually move events
4. **Track effectiveness**: Note which study methods work best for you
5. **Stay flexible**: Life happens - adjust the schedule when needed

## Troubleshooting

### "Credentials file not found"
Make sure you downloaded the OAuth credentials and saved them to `~/.credentials/credentials.json`

### "Calendar not found" 
Double-check your calendar ID - it should look like an email address

### Not enough study time scheduled
- Check if you have enough free time in your calendar
- Adjust `start_hour` and `end_hour` to expand available time
- Reduce target hours if your schedule is very busy

### Events not appearing
- Check that you used the `--execute` flag
- Verify the target calendar ID
- Look for error messages in the output

## License

Free to use and modify for personal use.
