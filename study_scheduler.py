#!/usr/bin/env python3
"""
Study Scheduler - Organizes your week of studying based on class schedule
Reads from Google Calendar and schedules study sessions intelligently
"""

import os
import datetime
import pickle
import json
from pathlib import Path
from typing import List, Dict, Tuple
from dataclasses import dataclass
from zoneinfo import ZoneInfo
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# Google Calendar API scopes
SCOPES = ['https://www.googleapis.com/auth/calendar']

@dataclass
class TimeSlot:
    """Represents a time slot in the calendar"""
    start: datetime.datetime
    end: datetime.datetime
    
    def duration_hours(self) -> float:
        """Return duration in hours"""
        return (self.end - self.start).total_seconds() / 3600
    
    def overlaps(self, other: 'TimeSlot') -> bool:
        """Check if this slot overlaps with another"""
        return self.start < other.end and self.end > other.start


@dataclass
class ClassEvent:
    """Represents a class from the calendar"""
    name: str
    start: datetime.datetime
    end: datetime.datetime
    calendar_id: str
    
    def duration_hours(self) -> float:
        return (self.end - self.start).total_seconds() / 3600


class StudyScheduler:
    def __init__(self, classes_calendar_id: str, study_calendar_id: str = None, config_path: Path = None):
        """
        Initialize the study scheduler
        
        Args:
            classes_calendar_id: The calendar ID that contains only classes
            study_calendar_id: Optional calendar ID for existing study sessions
            config_path: Path to the config JSON file
        """
        self.classes_calendar_id = classes_calendar_id
        self.study_calendar_id = study_calendar_id
        self.config_path = config_path or Path.home() / '.config' / 'study_scheduler_config.json'
        self.service = None
        self.authenticate()
    
    def authenticate(self):
        """Authenticate with Google Calendar API"""
        creds = None
        token_path = Path.home() / '.credentials' / 'study_scheduler_token.pickle'
        creds_path = Path.home() / '.credentials' / 'credentials.json'
        
        # Create credentials directory if it doesn't exist
        token_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Load existing credentials
        if token_path.exists():
            with open(token_path, 'rb') as token:
                creds = pickle.load(token)
        
        # If no valid credentials, authenticate
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not creds_path.exists():
                    print(f"\nPlease download your Google Calendar API credentials:")
                    print(f"1. Go to https://console.cloud.google.com/")
                    print(f"2. Create a project and enable Google Calendar API")
                    print(f"3. Create OAuth 2.0 credentials (Desktop app)")
                    print(f"4. Download and save as: {creds_path}")
                    raise FileNotFoundError(f"Credentials file not found at {creds_path}")
                
                flow = InstalledAppFlow.from_client_secrets_file(str(creds_path), SCOPES)
                try:
                    creds = flow.run_local_server(port=0, access_type='offline', prompt='consent')
                except Exception as e:
                    if 'mismatching_state' in str(e).lower():
                        print("\nOAuth state mismatch detected. Retrying authentication...")
                        print("If this persists, try closing all browser windows and running again.")
                        flow = InstalledAppFlow.from_client_secrets_file(str(creds_path), SCOPES)
                        creds = flow.run_local_server(port=0, access_type='offline', prompt='consent')
                    else:
                        raise
            
            # Save credentials
            with open(token_path, 'wb') as token:
                pickle.dump(creds, token)
        
        self.service = build('calendar', 'v3', credentials=creds)
        print("✓ Authenticated with Google Calendar")
    
    def load_or_create_config(self, classes: List[ClassEvent], args: Dict) -> Dict:
        """
        Load existing config or create new one by asking user for preferences
        
        Args:
            classes: List of class events from calendar
            args: Command line arguments to save in config
            
        Returns:
            Configuration dictionary
        """
        # Check if config exists
        if self.config_path.exists():
            print(f"\n✓ Found existing config at {self.config_path}")
            with open(self.config_path, 'r') as f:
                config = json.load(f)
            print("To reconfigure, edit the JSON file or delete it and run again.")
            return config
        
        # Create new config
        print(f"\n📝 No config found. Creating new configuration...")
        print("=" * 60)
        
        # Get unique class names
        unique_classes = {}
        for class_event in classes:
            if class_event.name not in unique_classes:
                unique_classes[class_event.name] = class_event
        
        class_configs = {}
        
        print(f"\nFound {len(unique_classes)} unique classes. Let's configure each one:\n")
        
        for class_name in sorted(unique_classes.keys()):
            print(f"Class: {class_name}")
            
            while True:
                try:
                    reviews = input(f"  How many review sessions per week? (default: 1): ").strip()
                    reviews = int(reviews) if reviews else 1
                    if reviews < 0:
                        print("  Please enter a non-negative number.")
                        continue
                    break
                except ValueError:
                    print("  Please enter a valid number.")
            
            while True:
                try:
                    problems = input(f"  How many practice problem sessions per week? (default: 1): ").strip()
                    problems = int(problems) if problems else 1
                    if problems < 0:
                        print("  Please enter a non-negative number.")
                        continue
                    break
                except ValueError:
                    print("  Please enter a valid number.")
            
            class_configs[class_name] = {
                'reviews_per_week': reviews,
                'problems_per_week': problems
            }
            print()
        
        # Build full config
        config = {
            'class_configs': class_configs,
            'global_settings': {
                'calendar_id': args.get('calendar'),
                'study_calendar_id': args.get('study_calendar'),
                'target_calendar': args.get('target_calendar', 'primary'),
                'time_windows': args.get('time_windows'),
                'review_ratio': args.get('review_ratio', 0.75)
            }
        }
        
        # Save config
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.config_path, 'w') as f:
            json.dump(config, f, indent=2)
        
        print("=" * 60)
        print(f"✓ Configuration saved to {self.config_path}")
        print("You can edit this file directly to change preferences.")
        print("=" * 60)
        
        return config
    
    def get_week_range(self, start_date: datetime.date = None) -> Tuple[datetime.datetime, datetime.datetime]:
        """Get the start and end of the week (Monday to Sunday)"""
        if start_date is None:
            start_date = datetime.date.today()
        
        # Find Monday of the week
        monday = start_date - datetime.timedelta(days=start_date.weekday())
        sunday = monday + datetime.timedelta(days=6)
        
        start_datetime = datetime.datetime.combine(monday, datetime.time(0, 0))
        end_datetime = datetime.datetime.combine(sunday, datetime.time(23, 59, 59))
        
        return start_datetime, end_datetime
    
    def get_classes(self, start_date: datetime.datetime, end_date: datetime.datetime) -> List[ClassEvent]:
        """Fetch classes from the classes calendar"""
        events_result = self.service.events().list(
            calendarId=self.classes_calendar_id,
            timeMin=start_date.isoformat() + 'Z',
            timeMax=end_date.isoformat() + 'Z',
            singleEvents=True,
            orderBy='startTime'
        ).execute()
        
        events = events_result.get('items', [])
        classes = []
        
        for event in events:
            if 'dateTime' in event['start']:
                start = datetime.datetime.fromisoformat(event['start']['dateTime'].replace('Z', '+00:00'))
                end = datetime.datetime.fromisoformat(event['end']['dateTime'].replace('Z', '+00:00'))
                # Convert to local time
                start = start.replace(tzinfo=None)
                end = end.replace(tzinfo=None)
                
                classes.append(ClassEvent(
                    name=event.get('summary', 'Unnamed Class'),
                    start=start,
                    end=end,
                    calendar_id=self.classes_calendar_id
                ))
        
        return classes
    
    def get_all_busy_times(self, start_date: datetime.datetime, end_date: datetime.datetime) -> Tuple[List[TimeSlot], List[TimeSlot], List[TimeSlot]]:
        """
        Get all busy times from all calendars
        
        Returns:
            Tuple of (non_study_busy_times, study_busy_times, classes_busy_times)
        """
        busy_times = []
        study_busy_times = []
        classes_busy_times = []
        
        # Get list of all calendars
        calendar_list = self.service.calendarList().list().execute()
        
        for calendar in calendar_list.get('items', []):
            calendar_id = calendar['id']
            is_study_calendar = (self.study_calendar_id and calendar_id == self.study_calendar_id)
            is_classes_calendar = (calendar_id == self.classes_calendar_id)
            
            try:
                events_result = self.service.events().list(
                    calendarId=calendar_id,
                    timeMin=start_date.isoformat() + 'Z',
                    timeMax=end_date.isoformat() + 'Z',
                    singleEvents=True,
                    orderBy='startTime'
                ).execute()
                
                for event in events_result.get('items', []):
                    if 'dateTime' in event['start']:
                        start = datetime.datetime.fromisoformat(event['start']['dateTime'].replace('Z', '+00:00'))
                        end = datetime.datetime.fromisoformat(event['end']['dateTime'].replace('Z', '+00:00'))
                        start = start.replace(tzinfo=None)
                        end = end.replace(tzinfo=None)
                        
                        slot = TimeSlot(start=start, end=end)
                        if is_classes_calendar:
                            classes_busy_times.append(slot)
                        elif is_study_calendar:
                            study_busy_times.append(slot)
                        else:
                            busy_times.append(slot)
            except Exception as e:
                print(f"Warning: Could not access calendar {calendar.get('summary', calendar_id)}: {e}")
        
        return busy_times, study_busy_times, classes_busy_times
    
    def find_available_slots(self, date: datetime.date, 
                            non_study_busy: List[TimeSlot],
                            study_busy: List[TimeSlot],
                            classes_busy: List[TimeSlot],
                            time_windows: List[Tuple[int, int]] = None) -> List[TimeSlot]:
        """
        Find available time slots on a given date with buffer requirements
        
        Args:
            date: Date to find slots for
            non_study_busy: Busy times from non-study calendars (30 min buffer before/after)
            study_busy: Busy times from study calendar (15 min buffer before/after)
            classes_busy: Busy times from classes calendar (30 min buffer BEFORE, 15 min AFTER)
            time_windows: List of (start_hour, end_hour) tuples for allowed study times
                         Default: [(9, 13), (16, 20.5)] = 9am-1pm and 4pm-8:30pm
                         NOTE: Buffers are NOT applied at time window boundaries
        """
        if time_windows is None:
            time_windows = [(9, 13), (16, 21)]  # 9am-1pm and 4pm-8:30pm
        
        # Combine all busy times with appropriate buffers
        all_busy = []
        
        # Add classes with 30 min buffer BEFORE, 15 min AFTER
        for busy in classes_busy:
            if busy.start.date() == date:
                buffered_start = busy.start - datetime.timedelta(minutes=30)
                buffered_end = busy.end + datetime.timedelta(minutes=15)
                all_busy.append(TimeSlot(start=buffered_start, end=buffered_end))
        
        # Add non-study events with 30-minute buffer BEFORE and AFTER
        for busy in non_study_busy:
            if busy.start.date() == date:
                buffered_start = busy.start - datetime.timedelta(minutes=30)
                buffered_end = busy.end + datetime.timedelta(minutes=30)
                all_busy.append(TimeSlot(start=buffered_start, end=buffered_end))
        
        # Add study events with 15-minute buffer BEFORE and AFTER
        for busy in study_busy:
            if busy.start.date() == date:
                buffered_start = busy.start - datetime.timedelta(minutes=15)
                buffered_end = busy.end + datetime.timedelta(minutes=15)
                all_busy.append(TimeSlot(start=buffered_start, end=buffered_end))
        
        # Sort by start time
        all_busy.sort(key=lambda x: x.start)
        
        # Find available slots within time windows (no buffers at window boundaries)
        available = []
        
        for start_hour, end_hour in time_windows:
            # Convert hours to time (handle decimals like 20.5 for 8:30pm)
            start_minutes = int((start_hour % 1) * 60)
            end_minutes = int((end_hour % 1) * 60)
            
            window_start = datetime.datetime.combine(
                date, 
                datetime.time(int(start_hour), start_minutes)
            )
            window_end = datetime.datetime.combine(
                date, 
                datetime.time(int(end_hour), end_minutes)
            )
            
            current_time = window_start
            
            for busy in all_busy:
                # Skip if busy time is outside this window
                if busy.end <= window_start or busy.start >= window_end:
                    continue
                
                # Add available slot before this busy time
                if current_time < busy.start:
                    slot_end = min(busy.start, window_end)
                    if current_time < slot_end:
                        available.append(TimeSlot(start=current_time, end=slot_end))
                
                current_time = max(current_time, busy.end)
            
            # Add remaining time at end of window (no buffer at window boundary)
            if current_time < window_end:
                available.append(TimeSlot(start=current_time, end=window_end))
        
        return available
    
    def schedule_per_class_review(self, classes: List[ClassEvent], 
                                  non_study_busy: List[TimeSlot],
                                  study_busy: List[TimeSlot],
                                  classes_busy: List[TimeSlot],
                                  week_start: datetime.datetime,
                                  week_end: datetime.datetime,
                                  time_windows: List[Tuple[int, int]] = None,
                                  review_duration_ratio: float = 0.75,
                                  config: Dict = None) -> List[Dict]:
        """
        Schedule review sessions with priority logic:
        1. First try to schedule reviews on same day as lectures
        2. If more reviews needed than lectures, add extra reviews on days without reviews for that class
        3. Process classes in order of review count (highest first) to ensure priority
        
        Args:
            classes: List of class events to create reviews for
            non_study_busy: Non-study busy time slots
            study_busy: Existing study sessions
            classes_busy: Class time slots
            week_start: Start of the week
            week_end: End of the week
            time_windows: Optional time windows for scheduling
            review_duration_ratio: Duration multiplier for reviews (default 0.75)
            config: Configuration dictionary with per-class settings
        
        Returns:
            List of review session dictionaries
        """
        review_sessions = []
        
        # Group classes by name to get all occurrences
        classes_by_name = {}
        for class_event in classes:
            if class_event.name not in classes_by_name:
                classes_by_name[class_event.name] = []
            classes_by_name[class_event.name].append(class_event)
        
        # Sort classes by start time within each group
        for class_name in classes_by_name:
            classes_by_name[class_name].sort(key=lambda x: x.start)
        
        # Create a list of (class_name, reviews_wanted) and sort by reviews_wanted descending
        class_review_priorities = []
        for class_name in classes_by_name.keys():
            reviews_wanted = 1  # default
            if config and 'class_configs' in config:
                class_config = config['class_configs'].get(class_name, {})
                reviews_wanted = class_config.get('reviews_per_week', 1)
            class_review_priorities.append((class_name, reviews_wanted))
        
        # Sort by number of reviews (descending) to prioritize classes needing more reviews
        class_review_priorities.sort(key=lambda x: x[1], reverse=True)
        
        # Process each class in priority order
        for class_name, reviews_wanted in class_review_priorities:
            if reviews_wanted == 0:
                continue
            
            class_occurrences = classes_by_name[class_name]
            num_lectures = len(class_occurrences)
            reviews_scheduled = 0
            days_with_reviews = set()  # Track which days already have reviews for this class
            
            # Phase 1: Schedule reviews on same day as lectures (prioritize latest lectures if more reviews than lectures)
            if reviews_wanted <= num_lectures:
                # Schedule reviews for the first N lectures
                lectures_to_review = class_occurrences[:reviews_wanted]
            else:
                # If more reviews than lectures, review all lectures first
                lectures_to_review = class_occurrences[:]
            
            for class_event in lectures_to_review:
                duration = class_event.duration_hours() * review_duration_ratio
                class_day = class_event.end.date()
                
                # Try to schedule on same day after the class
                available_slots = self.find_available_slots(
                    class_day, 
                    non_study_busy, 
                    study_busy,
                    classes_busy,
                    time_windows
                )
                
                scheduled = False
                for slot in available_slots:
                    # Prefer slots after class ends
                    ideal_start = class_event.end + datetime.timedelta(minutes=30)
                    if slot.start < ideal_start:
                        continue
                    
                    if slot.duration_hours() >= duration:
                        session_start = slot.start
                        session_end = session_start + datetime.timedelta(hours=duration)
                        
                        review_sessions.append({
                            'summary': f'📝 Review: {class_event.name}',
                            'description': f'Per-class review: Rewrite notes, fill gaps, active recall (3-5 takeaways)',
                            'start': session_start,
                            'end': session_end,
                            'colorId': '7',
                            'original_class_date': class_event.start.date()
                        })
                        scheduled = True
                        reviews_scheduled += 1
                        days_with_reviews.add(class_day)
                        
                        study_busy.append(TimeSlot(start=session_start, end=session_end))
                        break
                
                if not scheduled:
                    # If can't schedule on same day, try other days avoiding days with reviews
                    scheduled = self._schedule_review_on_alternative_day(
                        class_event, duration, week_start, week_end,
                        non_study_busy, study_busy, classes_busy, time_windows,
                        days_with_reviews, review_sessions, class_day
                    )
                    if scheduled:
                        reviews_scheduled += 1
                    else:
                        print(f"  ⚠️  Could not schedule review {reviews_scheduled + 1} for {class_event.name}")
            
            # Phase 2: If we need more reviews than lectures, schedule extra reviews
            extra_reviews_needed = reviews_wanted - reviews_scheduled
            if extra_reviews_needed > 0:
                # Use the last lecture as reference for duration
                reference_lecture = class_occurrences[-1]
                duration = reference_lecture.duration_hours() * review_duration_ratio
                
                for _ in range(extra_reviews_needed):
                    scheduled = self._schedule_review_on_alternative_day(
                        reference_lecture, duration, week_start, week_end,
                        non_study_busy, study_busy, classes_busy, time_windows,
                        days_with_reviews, review_sessions, None
                    )
                    if scheduled:
                        reviews_scheduled += 1
                    else:
                        print(f"  ⚠️  Could not schedule extra review {reviews_scheduled + 1}/{reviews_wanted} for {class_name}")
        
        return review_sessions
    
    def _schedule_review_on_alternative_day(self, class_event: ClassEvent, duration: float,
                                           week_start: datetime.datetime, week_end: datetime.datetime,
                                           non_study_busy: List[TimeSlot], study_busy: List[TimeSlot],
                                           classes_busy: List[TimeSlot], time_windows: List[Tuple[int, int]],
                                           days_with_reviews: set, review_sessions: List[Dict],
                                           preferred_day: datetime.date = None) -> bool:
        """
        Schedule a review on an alternative day, avoiding days that already have reviews for this class
        
        Returns:
            True if scheduled successfully, False otherwise
        """
        # Build list of dates to try, excluding days with reviews
        dates_to_try = []
        
        # If we have a preferred day and it's not in days_with_reviews, prioritize it
        if preferred_day and preferred_day not in days_with_reviews:
            dates_to_try.append(preferred_day)
        
        # Add all other days in the week, excluding days with reviews
        current_date = week_start.date()
        while current_date <= week_end.date():
            if current_date not in days_with_reviews and (not preferred_day or current_date != preferred_day):
                dates_to_try.append(current_date)
            current_date += datetime.timedelta(days=1)
        
        # Try each date
        for try_date in dates_to_try:
            available_slots = self.find_available_slots(
                try_date, 
                non_study_busy, 
                study_busy,
                classes_busy,
                time_windows
            )
            
            for slot in available_slots:
                if slot.duration_hours() >= duration:
                    session_start = slot.start
                    session_end = session_start + datetime.timedelta(hours=duration)
                    
                    review_sessions.append({
                        'summary': f'📝 Review: {class_event.name}',
                        'description': f'Per-class review: Rewrite notes, fill gaps, active recall (3-5 takeaways)\n' + 
                                     f'(Class is on {class_event.start.strftime("%a %m/%d")})',
                        'start': session_start,
                        'end': session_end,
                        'colorId': '7',
                        'original_class_date': class_event.start.date()
                    })
                    
                    days_with_reviews.add(try_date)
                    study_busy.append(TimeSlot(start=session_start, end=session_end))
                    return True
        
        return False
    
    def schedule_practice_problems(self, available_slots: List[TimeSlot], 
                                   classes: List[ClassEvent],
                                   study_busy: List[TimeSlot],
                                   week_end: datetime.datetime = None,
                                   session_duration: float = 1.0,
                                   config: Dict = None,
                                   review_sessions: List[Dict] = None) -> List[Dict]:
        """
        Schedule practice problem sessions based on per-class config
        Avoids scheduling practice problems on days with reviews for the same class
        """
        sessions = []
        
        # Build a map of class_name -> set of days with reviews
        days_with_reviews_by_class = {}
        if review_sessions:
            for review in review_sessions:
                # Extract class name from review summary (format: "📝 Review: ClassName")
                if 'Review:' in review['summary']:
                    class_name = review['summary'].split('Review:')[1].strip()
                    if class_name not in days_with_reviews_by_class:
                        days_with_reviews_by_class[class_name] = set()
                    days_with_reviews_by_class[class_name].add(review['start'].date())
        
        # Group classes by name
        classes_by_name = {}
        for class_event in classes:
            if class_event.name not in classes_by_name:
                classes_by_name[class_event.name] = class_event
        
        # For each unique class, schedule the configured number of problem sessions
        for class_name in classes_by_name.keys():
            # Get configured number of problem sessions for this class
            problems_wanted = 1  # default
            if config and 'class_configs' in config:
                class_config = config['class_configs'].get(class_name, {})
                problems_wanted = class_config.get('problems_per_week', 1)
            
            if problems_wanted == 0:
                continue
            
            problems_scheduled = 0
            days_with_reviews = days_with_reviews_by_class.get(class_name, set())
            
            for slot in available_slots:
                if problems_scheduled >= problems_wanted:
                    break
                
                # Skip if slot is past week end
                if week_end and slot.start > week_end:
                    continue
                
                # Skip if this day has a review for this class
                if slot.start.date() in days_with_reviews:
                    continue
                
                # Check if this slot is already used
                session_start = slot.start
                session_end = slot.start + datetime.timedelta(hours=session_duration)
                slot_taken = False
                for busy in study_busy:
                    if TimeSlot(start=session_start, end=session_end).overlaps(busy):
                        slot_taken = True
                        break
                
                if slot_taken:
                    continue
                
                if slot.duration_hours() >= session_duration:
                    sessions.append({
                        'summary': f'🎯 Practice Problems: {class_name}',
                        'description': 'Active problem-solving: Attempt problems, check solutions, correct errors',
                        'start': session_start,
                        'end': session_end,
                        'colorId': '11'  # Red
                    })
                    problems_scheduled += 1
                    
                    # Mark this slot as busy
                    study_busy.append(TimeSlot(start=session_start, end=session_end))
        
        return sessions
    
    def schedule_spaced_review(self, available_slots: List[TimeSlot], 
                               target_hours: float = 3,
                               week_end: datetime.datetime = None,
                               scheduled_days: set = None) -> List[Dict]:
        """
        Schedule spaced cumulative review sessions
        Never schedule two spaced reviews on the same day
        """
        sessions = []
        hours_scheduled = 0
        session_duration = 1.0  # 1 hour sessions
        days_used = set() if scheduled_days is None else scheduled_days
        
        for slot in available_slots:
            if hours_scheduled >= target_hours:
                break
            
            # Skip if slot is past week end
            if week_end and slot.start > week_end:
                continue
            
            # Skip if we already scheduled a spaced review on this day
            if slot.start.date() in days_used:
                continue
            
            if slot.duration_hours() >= session_duration:
                # Alternate between recent and older material
                if len(sessions) % 2 == 0:
                    summary = '🔄 Spaced Review: Last Week'
                    description = 'Review material from previous week using flashcards/summary sheets'
                else:
                    summary = '🔄 Spaced Review: Past Topics'
                    description = 'Review older material (1 month ago) - formulas, laws, key concepts'
                
                sessions.append({
                    'summary': summary,
                    'description': description,
                    'start': slot.start,
                    'end': slot.start + datetime.timedelta(hours=session_duration),
                    'colorId': '9'  # Blue
                })
                hours_scheduled += session_duration
                days_used.add(slot.start.date())
        
        return sessions
    
    def schedule_integrated_review(self, available_slots: List[TimeSlot], 
                                   target_hours: float = 1.5,
                                   week_end: datetime.datetime = None) -> List[Dict]:
        """Schedule integrated/interleaved review sessions"""
        sessions = []
        hours_scheduled = 0
        session_duration = 1.0  # 1 hour sessions (2 Pomodoros)
        
        for slot in available_slots:
            if hours_scheduled >= target_hours:
                break
            
            # Skip if slot is past week end
            if week_end and slot.start > week_end:
                continue
            
            if slot.duration_hours() >= session_duration:
                sessions.append({
                    'summary': '🔀 Integrated Review',
                    'description': 'Interleaved session: Switch between subjects (25-30min Pomodoros)',
                    'start': slot.start,
                    'end': slot.start + datetime.timedelta(hours=session_duration),
                    'colorId': '10'  # Green
                })
                hours_scheduled += session_duration
        
        return sessions
    
    def print_calendar_view(self, start_date: datetime.datetime, end_date: datetime.datetime,
                           existing_events: List[Dict], new_events: List[Dict]):
        """Print a calendar view with existing (green) and new (red) events"""
        # ANSI color codes
        GREEN = '\033[92m'
        RED = '\033[91m'
        RESET = '\033[0m'
        BOLD = '\033[1m'
        
        # Combine all events and sort by start time
        all_events = []
        for event in existing_events:
            all_events.append({**event, 'is_new': False})
        for event in new_events:
            all_events.append({**event, 'is_new': True})
        
        all_events.sort(key=lambda x: x['start'])
        
        # Group by day
        events_by_day = {}
        current_date = start_date.date()
        while current_date <= end_date.date():
            events_by_day[current_date] = []
            current_date += datetime.timedelta(days=1)
        
        for event in all_events:
            day = event['start'].date()
            if day in events_by_day:
                events_by_day[day].append(event)
        
        # Print calendar view
        print("\n" + "=" * 80)
        print(f"{BOLD}CALENDAR VIEW{RESET}")
        print("=" * 80)
        print(f"{GREEN}■ Existing Events{RESET}  |  {RED}■ New Events (to be created){RESET}")
        print("=" * 80)
        
        for day in sorted(events_by_day.keys()):
            day_name = day.strftime('%A, %B %d, %Y')
            print(f"\n{BOLD}{day_name}{RESET}")
            print("-" * 80)
            
            if not events_by_day[day]:
                print("  (no events)")
            else:
                for event in events_by_day[day]:
                    color = RED if event['is_new'] else GREEN
                    time_str = f"{event['start'].strftime('%I:%M %p')} - {event['end'].strftime('%I:%M %p')}"
                    duration = (event['end'] - event['start']).total_seconds() / 3600
                    
                    print(f"  {color}▪{RESET} {time_str:<25} {color}{event['summary']}{RESET} ({duration:.1f}h)")
        
        print("\n" + "=" * 80)
    
    def create_calendar_events(self, events: List[Dict], target_calendar_id: str = 'primary', dry_run: bool = True):
        """Create events in Google Calendar"""
        if dry_run:
            return
        
        # Get the calendar's timezone
        try:
            calendar = self.service.calendars().get(calendarId=target_calendar_id).execute()
            timezone = calendar.get('timeZone', 'UTC')
        except:
            timezone = 'UTC'
        
        print(f"\nCreating {len(events)} events in calendar...")
        for event in events:
            body = {
                'summary': event['summary'],
                'description': event['description'],
                'start': {
                    'dateTime': event['start'].isoformat(),
                    'timeZone': timezone,
                },
                'end': {
                    'dateTime': event['end'].isoformat(),
                    'timeZone': timezone,
                },
                'colorId': event.get('colorId', '1')
            }
            
            try:
                self.service.events().insert(calendarId=target_calendar_id, body=body).execute()
                print(f"✓ Created: {event['summary']}")
            except Exception as e:
                print(f"✗ Failed to create {event['summary']}: {e}")
    
    def generate_schedule(self, week_start: datetime.date = None, 
                         dry_run: bool = True,
                         time_windows: List[Tuple[int, int]] = None,
                         review_duration_ratio: float = 0.75,
                         target_calendar: str = 'primary',
                         config: Dict = None):
        """
        Generate the complete study schedule
        
        Args:
            week_start: Start date of the week
            dry_run: If True, only preview without creating events
            time_windows: List of (start_hour, end_hour) tuples for allowed study times
                         Default: [(9, 13), (16, 20.5)]
            review_duration_ratio: Ratio of class duration for review (default 0.75)
            target_calendar: Calendar ID to create events in
            config: Configuration dictionary with per-class settings
        """
        print("=" * 60)
        print("STUDY SCHEDULER")
        print("=" * 60)
        
        # Get week range
        start_date, end_date = self.get_week_range(week_start)
        print(f"\nScheduling for week: {start_date.date()} to {end_date.date()}")
        
        if time_windows:
            print(f"\nStudy time windows:")
            for start_h, end_h in time_windows:
                start_min = int((start_h % 1) * 60)
                end_min = int((end_h % 1) * 60)
                print(f"  - {int(start_h):02d}:{start_min:02d} to {int(end_h):02d}:{end_min:02d}")
        
        # Get classes
        print("\nFetching classes...")
        classes = self.get_classes(start_date, end_date)
        print(f"Found {len(classes)} classes")
        for c in classes:
            print(f"  - {c.name}: {c.start.strftime('%a %m/%d %I:%M %p')} - {c.end.strftime('%I:%M %p')}")
        
        # Get all busy times
        print("\nFetching all calendar events...")
        non_study_busy, study_busy, classes_busy = self.get_all_busy_times(start_date, end_date)
        print(f"Found {len(non_study_busy)} non-study busy slots")
        print(f"Found {len(classes_busy)} classes")
        if self.study_calendar_id:
            print(f"Found {len(study_busy)} existing study sessions")
        
        all_study_sessions = []
        
        # 1. Schedule per-class reviews FIRST (prioritizing same-day scheduling)
        print(f"\n1. Scheduling per-class reviews ({int(review_duration_ratio*100)}% of class duration)...")
        print("   Priority: Same day as lecture > Alternative days (avoiding days with reviews)")
        print("   Processing order: Classes with most reviews first")
        print("   Buffers: classes 30min before/15min after, study events 15min before/after")
        if config:
            print("   Using per-class config from JSON")
        review_sessions = self.schedule_per_class_review(
            classes, non_study_busy, study_busy, classes_busy, start_date, end_date, time_windows,
            review_duration_ratio, config
        )
        all_study_sessions.extend(review_sessions)
        # Note: study_busy is already updated inside schedule_per_class_review
        
        # 2. Schedule practice problems SECOND
        print("\n2. Scheduling practice problems...")
        if config:
            print("   Using per-class config from JSON")
        all_available = []
        current_date = start_date.date()
        while current_date <= end_date.date():
            daily_slots = self.find_available_slots(
                current_date, non_study_busy, study_busy, classes_busy, time_windows
            )
            all_available.extend(daily_slots)
            current_date += datetime.timedelta(days=1)
        
        # Filter out small slots and sort by time
        all_available = [s for s in all_available if s.duration_hours() >= 1.0]
        all_available.sort(key=lambda x: x.start)
        
        practice_sessions = self.schedule_practice_problems(
            all_available, classes, study_busy, week_end=end_date, session_duration=1.0, config=config,
            review_sessions=review_sessions
        )
        all_study_sessions.extend(practice_sessions)
        # study_busy is already updated inside schedule_practice_problems
        
        # 3. Schedule integrated review THIRD
        print("\n3. Scheduling integrated reviews...")
        # Refresh available slots after practice sessions
        all_available = []
        current_date = start_date.date()
        while current_date <= end_date.date():
            daily_slots = self.find_available_slots(
                current_date, non_study_busy, study_busy, classes_busy, time_windows
            )
            all_available.extend(daily_slots)
            current_date += datetime.timedelta(days=1)
        
        all_available = [s for s in all_available if s.duration_hours() >= 1.0]
        all_available.sort(key=lambda x: x.start)
        
        integrated_sessions = self.schedule_integrated_review(
            all_available, target_hours=1.5, week_end=end_date
        )
        all_study_sessions.extend(integrated_sessions)
        # Update study_busy with integrated sessions
        for session in integrated_sessions:
            study_busy.append(TimeSlot(start=session['start'], end=session['end']))
        
        # 4. Schedule spaced review sessions LAST
        print("\n4. Scheduling spaced cumulative reviews...")
        # Refresh available slots after integrated reviews
        all_available = []
        current_date = start_date.date()
        while current_date <= end_date.date():
            daily_slots = self.find_available_slots(
                current_date, non_study_busy, study_busy, classes_busy, time_windows
            )
            all_available.extend(daily_slots)
            current_date += datetime.timedelta(days=1)
        
        all_available = [s for s in all_available if s.duration_hours() >= 1.0]
        all_available.sort(key=lambda x: x.start)
        
        spaced_sessions = self.schedule_spaced_review(
            all_available, target_hours=3, week_end=end_date
        )
        all_study_sessions.extend(spaced_sessions)
        for session in spaced_sessions:
            study_busy.append(TimeSlot(start=session['start'], end=session['end']))
        
        # Summary with detailed stats
        total_study_hours = sum((s['end'] - s['start']).total_seconds() / 3600 for s in all_study_sessions)
        
        # Calculate review stats
        same_day_reviews = sum(1 for r in review_sessions if r['start'].date() == r['original_class_date'])
        moved_reviews = len(review_sessions) - same_day_reviews
        missing_reviews = len(classes) - len(review_sessions)
        
        # Calculate hours for each type
        review_hours = sum((s['end'] - s['start']).total_seconds() / 3600 for s in review_sessions)
        practice_hours = sum((s['end'] - s['start']).total_seconds() / 3600 for s in practice_sessions)
        integrated_hours = sum((s['end'] - s['start']).total_seconds() / 3600 for s in integrated_sessions)
        spaced_hours = sum((s['end'] - s['start']).total_seconds() / 3600 for s in spaced_sessions)
        
        print(f"\n{'=' * 60}")
        print(f"SUMMARY")
        print(f"{'=' * 60}")
        print(f"Total study sessions: {len(all_study_sessions)}")
        print(f"Total study hours: {total_study_hours:.1f}h")
        print(f"\nBreakdown:")
        print(f"  📝 Per-class reviews: {len(review_sessions)}/{len(classes)} classes ({review_hours:.1f}h)")
        if same_day_reviews > 0:
            print(f"     ✓ {same_day_reviews} on same day as class")
        if moved_reviews > 0:
            print(f"     ⚠ {moved_reviews} moved to different day")
        if missing_reviews > 0:
            print(f"     ✗ {missing_reviews} could not be scheduled (consider adjusting time windows)")
        print(f"  🎯 Practice problems: {len(practice_sessions)} sessions ({practice_hours:.1f}h)")
        print(f"  🔀 Integrated review: {len(integrated_sessions)} sessions ({integrated_hours:.1f}h)")
        print(f"  🔄 Spaced review: {len(spaced_sessions)} sessions ({spaced_hours:.1f}h)")
        
        # Display calendar view in dry run mode
        if dry_run:
            # Get existing events for visualization
            existing_events = []
            
            # Add classes
            for class_event in classes:
                existing_events.append({
                    'summary': class_event.name,
                    'start': class_event.start,
                    'end': class_event.end,
                    'description': 'Class'
                })
            
            # Add other non-study busy times
            calendar_list = self.service.calendarList().list().execute()
            for calendar in calendar_list.get('items', []):
                calendar_id = calendar['id']
                if calendar_id == self.classes_calendar_id:
                    continue
                if self.study_calendar_id and calendar_id == self.study_calendar_id:
                    continue
                
                try:
                    events_result = self.service.events().list(
                        calendarId=calendar_id,
                        timeMin=start_date.isoformat() + 'Z',
                        timeMax=end_date.isoformat() + 'Z',
                        singleEvents=True,
                        orderBy='startTime'
                    ).execute()
                    
                    for event in events_result.get('items', []):
                        if 'dateTime' in event['start']:
                            evt_start = datetime.datetime.fromisoformat(event['start']['dateTime'].replace('Z', '+00:00')).replace(tzinfo=None)
                            evt_end = datetime.datetime.fromisoformat(event['end']['dateTime'].replace('Z', '+00:00')).replace(tzinfo=None)
                            existing_events.append({
                                'summary': event.get('summary', 'Busy'),
                                'start': evt_start,
                                'end': evt_end,
                                'description': ''
                            })
                except:
                    pass
            
            self.print_calendar_view(start_date, end_date, existing_events, all_study_sessions)
        
        # Create events
        self.create_calendar_events(all_study_sessions, target_calendar_id=target_calendar, dry_run=dry_run)
        
        return all_study_sessions


def main():
    """Main entry point"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Study Scheduler - Organize your week of studying')
    parser.add_argument('--calendar', '-c', help='Calendar ID for your classes calendar')
    parser.add_argument('--study-calendar', '-s', help='Calendar ID for existing study sessions (15 min buffer)')
    parser.add_argument('--week-start', '-w', help='Start date of week (YYYY-MM-DD), defaults to current week')
    parser.add_argument('--execute', '-e', action='store_true', help='Actually create events (default is dry-run)')
    parser.add_argument('--target-calendar', '-t', help='Target calendar ID to create events in')
    parser.add_argument('--time-windows', help='Study time windows in format "9-13,16-20.5" (default: 9-13,16-20.5)')
    parser.add_argument('--review-ratio', type=float, help='Review duration as ratio of class duration (default: 0.75 = 3/4)')
    parser.add_argument('--config', help='Path to config JSON file (default: ~/.config/study_scheduler_config.json)')
    
    args = parser.parse_args()
    
    # Initialize config path
    config_path = Path(args.config) if args.config else Path.home() / '.config' / 'study_scheduler_config.json'
    
    # Load existing config if it exists
    config = None
    calendar_id = args.calendar
    study_calendar_id = args.study_calendar
    
    if config_path.exists():
        with open(config_path, 'r') as f:
            config = json.load(f)
        print(f"✓ Loaded config from {config_path}")
        
        # Use config values if not provided in command line
        if not calendar_id:
            calendar_id = config['global_settings'].get('calendar_id')
        if not study_calendar_id:
            study_calendar_id = config['global_settings'].get('study_calendar_id')
    
    # Calendar ID is required (either from args or config)
    if not calendar_id:
        parser.error("--calendar is required (or set in config file)")
    
    week_start = None
    if args.week_start:
        week_start = datetime.datetime.strptime(args.week_start, '%Y-%m-%d').date()
    
    # Initialize scheduler
    scheduler = StudyScheduler(calendar_id, study_calendar_id, config_path)
    
    # Get classes first
    start_date, end_date = scheduler.get_week_range(week_start)
    classes = scheduler.get_classes(start_date, end_date)
    
    # Load or create config if not already loaded
    if config is None:
        args_dict = {
            'calendar': calendar_id,
            'study_calendar': study_calendar_id,
            'target_calendar': args.target_calendar or 'primary',
            'time_windows': args.time_windows,
            'review_ratio': args.review_ratio or 0.75
        }
        config = scheduler.load_or_create_config(classes, args_dict)
    
    # Parse time windows - command line overrides config
    time_windows = None
    if args.time_windows:
        time_windows = []
        for window in args.time_windows.split(','):
            start, end = window.split('-')
            time_windows.append((float(start), float(end)))
    elif config['global_settings'].get('time_windows'):
        time_windows = []
        for window in config['global_settings']['time_windows'].split(','):
            start, end = window.split('-')
            time_windows.append((float(start), float(end)))
    
    # Other settings - command line overrides config
    review_ratio = args.review_ratio if args.review_ratio is not None else config['global_settings'].get('review_ratio', 0.75)
    target_calendar = args.target_calendar if args.target_calendar else config['global_settings'].get('target_calendar', 'primary')
    
    scheduler.generate_schedule(
        week_start=week_start, 
        dry_run=not args.execute, 
        time_windows=time_windows,
        review_duration_ratio=review_ratio,
        target_calendar=target_calendar,
        config=config
    )
    
    if not args.execute:
        print("\n" + "=" * 60)
        print("This was a DRY RUN. No events were created.")
        print("Add --execute flag to actually create events in your calendar.")
        print("=" * 60)


if __name__ == '__main__':
    main()
