import os
import datetime
import json
import requests
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

app = Flask(__name__, static_folder='.')
CORS(app)
GEMINI_API_KEY = "AIzaSyAT3z6cQPhZDJjlyYI4bliXexzuwWNBZiw"
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-09-2025:generateContent?key={GEMINI_API_KEY}"


@app.route('/')
def serve_index():
    #Serves the index.html file to http://localhost:5000
    return send_from_directory('.', 'index.html')


def get_ai_study_plan(goal):
    # Sends the user goal to Gemini. Instructs the AI to be realistic and limit sessions per day.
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
    # Handles calendar insertion. Uses specific time slots (2 PM and 6 PM) to keep the schedule 'human'.
    if token_str == "DEMO_TOKEN" or not token_str:
        print("\n[MOCK SYNC] No real token. Printing efficient plan:")
        for s in sessions:
            print(f" -> Day {s.get('day_number', 1)}: {s['title']}")
        return ["https://calendar.google.com/demo-link"]

    try:
        creds = Credentials(token=token_str)
        service = build('calendar', 'v3', credentials=creds)
        scheduled_links = []

        # We'll set the schedule to start tomorrow
        now = datetime.datetime.now(datetime.timezone.utc)
        tomorrow = (now + datetime.timedelta(days=1)).date()

        # Preferred study slots (Hours in 24h format)
        # 14:00 (2 PM) and 18:00 (6 PM)
        time_slots = [14, 18]
        daily_session_count = {}

        for session in sessions:
            day_num = int(session.get('day_number', 1))
            day_offset = day_num - 1
            duration = int(session.get('duration_minutes', 60))

            # Calculate target date
            target_date = tomorrow + datetime.timedelta(days=day_offset)

            # Determine which time slot to use for this day
            count = daily_session_count.get(day_num, 0)
            # If AI gives > 2 sessions, it'll loop back to 2pm but that's unlikely now
            hour_slot = time_slots[count % len(time_slots)]
            daily_session_count[day_num] = count + 1

            # Create the datetime objects (Using UTC for consistency)
            start_dt = datetime.datetime.combine(target_date, datetime.time(hour=hour_slot))
            end_dt = start_dt + datetime.timedelta(minutes=duration)

            event = {
                'summary': f"📚 {session['title']}",
                'description': f"Day {day_num}: {session['description']}",
                'start': {
                    'dateTime': start_dt.isoformat() + 'Z',
                    'timeZone': 'UTC',
                },
                'end': {
                    'dateTime': end_dt.isoformat() + 'Z',
                    'timeZone': 'UTC',
                },
                'reminders': {'useDefault': True},
                'colorId': '5'  # Indigo color in Google Calendar
            }

            print(f"Scheduling Day {day_num} @ {hour_slot}:00 : {session['title']}...")
            created_event = service.events().insert(calendarId='primary', body=event).execute()
            scheduled_links.append(created_event.get('htmlLink'))

        return scheduled_links

    except Exception as e:
        print(f"❌ Calendar Sync Error: {e}")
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
    print("👉 Go to: http://localhost:5000")
    app.run(host='0.0.0.0', port=5000, debug=True)