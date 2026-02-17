import datetime
import json
import requests
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

# Setting static_folder to current directory so Flask serves your index.html
app = Flask(__name__, static_folder='.')
CORS(app)

# --- Configuration ---
GEMINI_API_KEY = "AIzaSyAT3z6cQPhZDJjlyYI4bliXexzuwWNBZiw"
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-09-2025:generateContent?key={GEMINI_API_KEY}"


@app.route('/')
def serve_index():
    return send_from_directory('.', 'index.html')


def get_ai_study_plan(goal):
    system_prompt = (
        "You are an expert, high-performance study coach. Your goal is to create a sustainable "
        "learning plan that avoids burnout. Analyze the user's goal and timeframe.\n\n"
        "RULES for the plan:\n"
        "1. Max 1 to 2 study sessions per day. No more.\n"
        "2. Each session MUST have: 'title', 'description', 'duration_minutes', and 'day_number'.\n"
        "3. The 'day_number' starts at 1 and goes up to the timeframe requested.\n"
        "4. If the user says '3 days', spread about 4-5 sessions total across those 3 days.\n"
        "5. Return ONLY valid JSON in a list format."
    )

    payload = {
        "contents": [{"parts": [{"text": goal}]}],
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "generationConfig": {"responseMimeType": "application/json"}
    }

    for delay in [1, 2, 4]:
        try:
            response = requests.post(GEMINI_URL, json=payload)
            if response.status_code == 200:
                result = response.json()
                text_content = result['candidates'][0]['content']['parts'][0]['text']
                return json.loads(text_content)
        except Exception as e:
            print(f"AI call failed: {e}. Retrying...")
            import time
            time.sleep(delay)
    return None


def schedule_in_calendar(token_str, sessions):
    if token_str == "DEMO_TOKEN" or not token_str:
        return ["https://calendar.google.com/demo-link"]

    try:
        creds = Credentials(token=token_str)
        service = build('calendar', 'v3', credentials=creds)

        scheduled_links = []
        now = datetime.datetime.now()
        tomorrow = (now + datetime.timedelta(days=1)).date()

        # Preferred study slots (2 PM and 6 PM Local Time)
        time_slots = [14, 18]
        daily_session_count = {}

        for session in sessions:
            day_num = int(session.get('day_number', 1))
            day_offset = day_num - 1
            duration = int(session.get('duration_minutes', 60))

            target_date = tomorrow + datetime.timedelta(days=day_offset)

            count = daily_session_count.get(day_num, 0)
            hour_slot = time_slots[count % len(time_slots)]
            daily_session_count[day_num] = count + 1

            # Create naive datetime objects
            start_dt = datetime.datetime.combine(target_date, datetime.time(hour=hour_slot))
            end_dt = start_dt + datetime.timedelta(minutes=duration)

            # --- Overlap Check & Bedtime Boundary Logic ---
            max_attempts = 4  # Try shifting up to 2 hours ahead MAX
            attempt = 0
            while attempt < max_attempts:

                # Format with IST offset (+05:30) for the API call
                time_min = start_dt.isoformat() + '+05:30'
                time_max = end_dt.isoformat() + '+05:30'

                events_result = service.events().list(
                    calendarId='primary',
                    timeMin=time_min,
                    timeMax=time_max,
                    singleEvents=True,
                    orderBy='startTime'
                ).execute()

                busy_events = events_result.get('items', [])

                if not busy_events:
                    break

                print(f"Slot {start_dt.strftime('%H:%M')} is busy. Shifting forward 30 mins...")
                start_dt += datetime.timedelta(minutes=30)
                end_dt += datetime.timedelta(minutes=30)
                attempt += 1

            if attempt == max_attempts:
                print(f"⚠️ Slots full for Day {day_num}. Pushing to next day 10:00 AM to avoid late nights.")
                # Push to next day morning to avoid 1 AM slots
                start_dt += datetime.timedelta(days=1)
                start_dt = start_dt.replace(hour=10, minute=0)
                end_dt = start_dt + datetime.timedelta(minutes=duration)
            # ------------------------------------------------

            event = {
                'summary': f"📚 {session['title']}",
                'description': f"Day {day_num}: {session['description']}",
                'start': {
                    'dateTime': start_dt.isoformat() + '+05:30',
                    'timeZone': 'Asia/Kolkata',
                },
                'end': {
                    'dateTime': end_dt.isoformat() + '+05:30',
                    'timeZone': 'Asia/Kolkata',
                },
                'reminders': {'useDefault': True},
                'colorId': '5'
            }

            created_event = service.events().insert(calendarId='primary', body=event).execute()
            scheduled_links.append(created_event.get('htmlLink'))

        return scheduled_links

    except Exception as e:
        print(f"❌ Calendar Sync Error: {str(e)}")
        return []


@app.route('/generate-plan', methods=['POST'])
def handle_plan():
    data = request.json
    goal = data.get('goal')
    if not goal:
        return jsonify({"error": "No goal provided"}), 400

    print(f"AI generating efficient multi-day plan for: {goal}")
    plan = get_ai_study_plan(goal)
    if not plan:
        return jsonify({"error": "AI failed to respond"}), 500

    return jsonify({"plan": plan})


@app.route('/sync-calendar', methods=['POST'])
def handle_sync():
    data = request.json
    plan = data.get('plan')
    token_obj = data.get('token', {})
    token_str = token_obj.get('token')

    if not plan or not token_str:
        return jsonify({"error": "Missing plan or auth token"}), 400

    links = schedule_in_calendar(token_str, plan)

    if not links:
        return jsonify({"error": "Failed to sync to calendar."}), 500

    return jsonify({
        "status": "success",
        "message": f"Successfully scheduled {len(links)} human-friendly sessions!",
        "links": links
    })


if __name__ == '__main__':
    print("\n🚀 AutoSchedule AI is live and efficient!")
    app.run(host='0.0.0.0', port=5000, debug=True)
