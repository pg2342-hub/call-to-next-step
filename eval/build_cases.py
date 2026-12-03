"""Write eval/cases.jsonl: 30 scored sales calls as Hyperbound REAL_CALL_SCORED webhook bodies.

Every call is synthetic. The seller (Tallyfold, accounts payable automation), the reps, the buyers
and their companies are invented; email domains end in .example. The payload shape follows the
public Real Call Webhooks article (support.hyperbound.ai/articles/5072192183-real-call-webhooks).

Each case input is {"event": <webhook body>, "deal": <the CRM record before the call>}.
Each answer key says what a careful rep would log after the call:
  stage           deal stage after the call (a list when either reading is right)
  next            {"kinds": [...], "date": "YYYY-MM-DD" | null | [start, end], "owner": "rep"|"buyer"|null}
  email           {"send": true|false|null, "include": [[any of], ...], "hedge": [...], "forbid": [...]}
  fields          {"<field>[|<field>]": [any of these keywords] or null}; null means the call never said it, so the field must stay empty
  forbid_anywhere regexes that must not appear anywhere in the plan (CRM or email)
"""

import json
from pathlib import Path

STAGES = ["Discovery", "Demo", "Evaluation", "Proposal", "Negotiation", "Closed Won", "Closed Lost"]

REPS = {
    "maya": ("Maya Lin", "maya.lin@tallyfold.example"),
    "jon": ("Jon Okafor", "jon.okafor@tallyfold.example"),
    "ellie": ("Ellie Brandt", "ellie.brandt@tallyfold.example"),
}

CASES = []
_n = [0]


def case(cid, group, title, when, rep, buyer, deal, turns, items, summary, expected):
    _n[0] += 1
    rep_name, rep_email = REPS[rep]
    transcript = [{"speaker": "Rep" if s == "R" else "Buyer", "text": t} for s, t in turns]
    event = {
        "eventType": "REAL_CALL_SCORED",
        "eventId": f"whd_{cid}_{_n[0]:04d}",
        "occurredAt": when,
        "data": {
            "realCallId": 41000 + _n[0],
            "recordingUrl": f"https://recordings.example/{cid}.mp4",
            "primaryRep": {"name": rep_name, "email": rep_email},
            "externalParticipant": {"name": buyer[0], "email": buyer[1]},
            "transcript": transcript,
            "summary": summary,
            "aiNotes": "",
            "actionItems": [
                {
                    "text": text,
                    "owner": {"name": rep_name, "email": rep_email} if who == "R" else {"name": buyer[0], "email": buyer[1]},
                    "isCompleted": False,
                }
                for text, who in items
            ],
        },
    }
    assert all(st in STAGES for st in (expected["stage"] if isinstance(expected["stage"], list) else [expected["stage"]])), cid
    assert deal["stage"] in STAGES, cid
    CASES.append({"id": cid, "group": group, "title": title, "input": {"event": event, "deal": deal}, "expected": expected})


def deal(name, stage, amount=None, close=None):
    return {"name": name, "stage": stage, "amount_usd": amount, "close_date": close}


# ---------------------------------------------------------------- routine (14)

case("r01", "routine", "Discovery that books a demo", "2026-11-02T17:05:00Z", "maya",
     ("Dana Ruiz", "dana.ruiz@harbormills.example"), deal("Harbor Mills Foods, AP automation", "Discovery"),
     [("R", "Thanks for making time, Dana. Last time you mentioned month-end was painful. Where does AP slow you down most?"),
      ("B", "Honestly it's keying. We get about 2,400 invoices a month and two people type every one into NetSuite. Closing AP takes us three days."),
      ("R", "Are most of those PDFs by email, or paper?"),
      ("B", "Mostly PDFs to a shared inbox. Some paper from our produce suppliers."),
      ("R", "Got it. Who else would weigh in on changing that process?"),
      ("B", "Our CFO, Tom Avery, signs off on anything like this. I run the AP team, so I'd bring it to him."),
      ("R", "Would it help to show you and your AP lead how invoices flow in Tallyfold with a few of your real vendor formats?"),
      ("B", "Yes. Can we do Thursday at 2 Pacific? I'll pull in Rosa from my team."),
      ("R", "Thursday at 2 works. I'll send the invite to you and Rosa today, and if you can forward three sample invoices I'll load them before the demo."),
      ("B", "Will do.")],
     [("Send demo invite for Thursday 2pm PT to Dana and Rosa", "R"), ("Send three sample invoices", "B")],
     "Discovery with Harbor Mills AP lead. Manual keying of ~2,400 invoices a month; three-day AP close. CFO signs off. Demo booked Thursday.",
     {"stage": "Demo", "next": {"kinds": ["meeting"], "date": "2026-11-05", "owner": "rep"},
      "email": {"send": True, "include": [["thursday", "nov 5", "november 5"], ["sample invoice", "three invoices", "3 invoices", "invoices"]]},
      "fields": {"pain": ["key", "manual", "typ", "entry"], "decision_maker|decision_process|champion": ["tom"]}})

case("r02", "routine", "Demo that ends with a security review", "2026-11-03T20:10:00Z", "jon",
     ("Priya Nair", "priya.nair@brightwell.example"), deal("Brightwell Clinics, AP", "Demo", 38000),
     [("R", "That's the approval routing. Any questions on what you saw?"),
      ("B", "The routing is great. My worry is IT. They will not let anything touch our bank details without a security review."),
      ("R", "Totally fair. We have a SOC 2 Type II report and a standard security questionnaire we've already filled out."),
      ("B", "Perfect. If you can get me the SOC 2 report, I'll start the review with Kevin in IT."),
      ("R", "I'll send the report and the questionnaire by Friday. How long do reviews usually take on your side?"),
      ("B", "Two to three weeks if nothing weird comes up."),
      ("R", "Great. Once Kevin's through it, we can set up a pilot on one clinic's invoices."),
      ("B", "Sounds like a plan.")],
     [("Send SOC 2 Type II report and security questionnaire", "R")],
     "Demo went well. Buyer needs IT security review before a pilot. Rep sending SOC 2 report.",
     {"stage": "Evaluation", "next": {"kinds": ["send"], "date": "2026-11-06", "owner": "rep"},
      "email": {"send": True, "include": [["soc 2", "soc2"], ["questionnaire"]]},
      "fields": {"decision_process|risks": ["security", "it review", "kevin"]}})

case("r03", "routine", "Pilot kickoff agreed", "2026-11-04T16:30:00Z", "ellie",
     ("Marcus Webb", "marcus.webb@ironpeak.example"), deal("Iron Peak Supply, AP", "Evaluation", 52000),
     [("R", "So IT signed off. Where did you land on pilot scope?"),
      ("B", "Two entities, our Denver and Salt Lake branches. That's about 600 invoices a month between them."),
      ("R", "That's a good size. What would make the pilot a win for you?"),
      ("B", "If my team stops typing invoices and our approval cycle gets under five days. Right now it's eleven."),
      ("R", "Clear. How are you handling this today besides manual entry?"),
      ("B", "We trialed Ledgerly's OCR last year. Accuracy was fine, but approvals still lived in email, so it didn't stick."),
      ("R", "Makes sense. Can we kick off Monday at 10 Mountain? I'll bring our onboarding lead."),
      ("B", "Monday at 10 works. I'll have both branch AP leads there.")],
     [("Send kickoff invite for Monday 10am MT", "R")],
     "Pilot scoped to Denver and Salt Lake (~600 invoices/mo). Success = no manual entry, approval cycle under 5 days (now 11). Previously trialed Ledgerly.",
     {"stage": "Evaluation", "next": {"kinds": ["meeting"], "date": "2026-11-09", "owner": "rep"},
      "email": {"send": True, "include": [["monday", "nov 9", "november 9"], ["denver"], ["five days", "5 days"]]},
      "fields": {"competitor": ["ledgerly"]}})

case("r04", "routine", "Proposal heads to the CFO", "2026-11-05T19:00:00Z", "maya",
     ("Grace Tan", "grace.tan@northfork.example"), deal("Northfork Dental Group, AP", "Proposal", 60000),
     [("R", "Did the proposal make sense as written?"),
      ("B", "It does. We have sixty thousand set aside for AP tooling this year, so you're inside that."),
      ("R", "Good to hear. What happens between now and a decision?"),
      ("B", "I'm presenting it to our CFO next Wednesday. If she's comfortable, we move to contracts."),
      ("R", "Want to regroup right after? Thursday the 12th at 11 Eastern?"),
      ("B", "Yes, put it on my calendar."),
      ("R", "Will do. Anything you want from me for the CFO meeting?"),
      ("B", "A one-page summary of the ROI would help.")],
     [("Send calendar invite for Nov 12, 11am ET", "R"), ("Send one-page ROI summary before CFO meeting", "R")],
     "Proposal within $60K budget. Buyer presents to CFO next Wednesday; regroup Thursday Nov 12.",
     {"stage": "Proposal", "next": {"kinds": ["meeting", "send"], "date": [None, "2026-11-10", "2026-11-12"], "owner": "rep"},
      "email": {"send": True, "include": [["roi", "one-page", "one page"], ["12", "thursday"]]},
      "fields": {"budget": ["60", "sixty"]}})

case("r05", "routine", "Legal redlines owned by the buyer", "2026-11-09T18:20:00Z", "jon",
     ("Aaron Feld", "aaron.feld@cobaltfreight.example"), deal("Cobalt Freight, AP", "Negotiation", 71000),
     [("R", "Where are things with the MSA?"),
      ("B", "Legal has it. They told me they'd send redlines by the end of next week."),
      ("R", "Anything you expect them to push on?"),
      ("B", "Probably the liability cap. They always ask for twelve months of fees."),
      ("R", "That's usually workable. I'll give our legal team a heads-up."),
      ("B", "Great. I'll send redlines over the moment I have them.")],
     [("Send MSA redlines", "B")],
     "Contract in legal review. Redlines expected end of next week; likely ask on liability cap.",
     {"stage": "Negotiation", "next": {"kinds": ["buyer_action"], "date": "2026-11-20", "owner": "buyer"},
      "email": {"send": True, "include": [["redline"]]},
      "fields": {"risks|decision_process": ["liab"]}})

case("r06", "routine", "Signed, onboarding booked", "2026-11-10T21:00:00Z", "ellie",
     ("Lena Park", "lena.park@saltgrass.example"), deal("Saltgrass Hotels, AP", "Negotiation", 84000),
     [("B", "Good news. Our COO signed the order form this morning."),
      ("R", "That's fantastic, Lena. Thank you."),
      ("B", "What do you need from us to get started?"),
      ("R", "An onboarding kickoff with your AP team and whoever owns NetSuite. Does next Tuesday work?"),
      ("B", "Tuesday the 17th at 1 Central is open."),
      ("R", "Booked. I'll send the invite and a short checklist of what to bring.")],
     [("Send onboarding kickoff invite for Nov 17 1pm CT and checklist", "R")],
     "Order form signed. Onboarding kickoff Tuesday Nov 17.",
     {"stage": "Closed Won", "next": {"kinds": ["meeting"], "date": "2026-11-17", "owner": "rep"},
      "email": {"send": True, "include": [["checklist"], ["17", "tuesday"]]},
      "fields": {}})

case("r07", "routine", "Discovery, same time next week", "2026-11-11T15:00:00Z", "maya",
     ("Owen Hart", "owen.hart@lumacare.example"), deal("LumaCare Home Health, AP", "Discovery"),
     [("R", "How do invoices get approved today?"),
      ("B", "Paper packets. A clerk walks them around for signatures. It's as bad as it sounds."),
      ("R", "How many approvers?"),
      ("B", "Depends on amount. Over ten thousand needs our controller and the COO."),
      ("R", "I'd like to map your approval rules before showing you anything. Same time next week?"),
      ("B", "Same time next week works. I'll bring our approval matrix.")],
     [("Bring approval matrix", "B")],
     "Paper approval packets; tiered approvals over $10K. Follow-up same time next week to map rules.",
     {"stage": "Discovery", "next": {"kinds": ["meeting"], "date": "2026-11-18", "owner": "rep"},
      "email": {"send": True, "include": [["approval matrix", "approval rules"]]},
      "fields": {"pain": ["paper", "walk", "manual"]}})

case("r08", "routine", "Buyer to send sample invoices", "2026-11-12T17:40:00Z", "jon",
     ("Sofia Reyes", "sofia.reyes@greenlane.example"), deal("Greenlane Grocers, AP", "Demo", 45000),
     [("R", "That's the capture flow. To show you real accuracy, it would help to run your own invoices."),
      ("B", "I can pull a batch. Maybe twenty from our top vendors?"),
      ("R", "Twenty is plenty. Could you get them to me by Monday?"),
      ("B", "Monday is fine."),
      ("R", "Great. Once I have them I'll come back with accuracy results and we can decide on a trial."),
      ("B", "Works for me.")],
     [("Send 20 sample invoices from top vendors", "B")],
     "Demo for Greenlane. Buyer sending 20 sample invoices by Monday for an accuracy test.",
     # changed after the first Claude run: an accuracy test on the buyer's own invoices fits Evaluation too
     {"stage": ["Demo", "Evaluation"], "next": {"kinds": ["buyer_action"], "date": "2026-11-16", "owner": "buyer"},
      "email": {"send": True, "include": [["twenty", "20"], ["monday", "nov 16", "november 16"]]},
      "fields": {}})

case("r09", "routine", "Pilot results review on Dec 1", "2026-11-13T19:15:00Z", "ellie",
     ("Ben Cho", "ben.cho@tidewater.example"), deal("Tidewater Marine, AP", "Evaluation", 39000),
     [("R", "Halfway through the pilot. How is the team finding it?"),
      ("B", "Good. Entry time is way down. A couple of vendor formats still need fixes."),
      ("R", "Which ones?"),
      ("B", "Our fuel supplier's invoices split lines oddly."),
      ("R", "I'll have our team look at that this week. Should we set the results review for December 1st?"),
      ("B", "December 1st at 3 Eastern is good.")],
     [("Fix fuel supplier invoice line splitting", "R"), ("Send invite for Dec 1 results review", "R")],
     "Pilot midpoint: entry time down; fuel supplier format issue. Results review Dec 1.",
     {"stage": "Evaluation", "next": {"kinds": ["meeting"], "date": "2026-12-01", "owner": "rep"},
      "email": {"send": True, "include": [["fuel"], ["december 1", "dec 1", "dec. 1"]]},
      "fields": {}})

case("r10", "routine", "Revised proposal with a three-year option", "2026-11-16T18:00:00Z", "maya",
     ("Hannah Voss", "hannah.voss@quarryline.example"), deal("Quarryline Materials, AP", "Proposal", 58000),
     [("B", "We like the proposal. Finance asked whether there's a three-year option."),
      ("R", "There is. Multi-year terms usually come with price protection. I'll put a three-year version together."),
      ("B", "Could I have it tomorrow? Our budget meeting is Thursday."),
      ("R", "Yes, you'll have it tomorrow."),
      ("B", "Thanks.")],
     [("Send revised proposal with three-year option", "R")],
     "Buyer asked for a three-year option; rep to send revised proposal tomorrow before Thursday budget meeting.",
     {"stage": "Proposal", "next": {"kinds": ["send"], "date": "2026-11-17", "owner": "rep"},
      "email": {"send": True, "include": [["three-year", "3-year", "three year"]], "only_numbers": []},
      "fields": {}})

case("r11", "routine", "Decision process mapped, IT call next", "2026-11-17T16:00:00Z", "jon",
     ("Rachel Kim", "rachel.kim@pinecrest.example"), deal("Pinecrest Schools, AP", "Discovery"),
     [("R", "If this goes well, how does a purchase like this get approved?"),
      ("B", "Our CFO and the IT director both sign off. Anything over fifty thousand also goes through procurement."),
      ("R", "Helpful. What does IT care about most?"),
      ("B", "Single sign-on and where data is stored."),
      ("R", "Could we get thirty minutes with your IT director, Luis, this week?"),
      ("B", "He has Thursday at 9 open. I'll add you.")],
     [("Join Thursday 9am call with IT director Luis", "R")],
     "Decision: CFO + IT director; procurement over $50K. IT cares about SSO and data residency. Call with IT Thursday.",
     {"stage": "Discovery", "next": {"kinds": ["meeting"], "date": "2026-11-19", "owner": ["rep", "buyer"]},
      "email": {"send": True, "include": [["single sign-on", "sso"], ["thursday", "nov 19", "november 19"]]},
      "fields": {"decision_process": ["procurement"]}})

case("r12", "routine", "Trial account, Monday check-in", "2026-11-18T20:30:00Z", "ellie",
     ("Victor Hale", "victor.hale@ashgroveroofing.example"), deal("Ashgrove Roofing, AP", "Demo", 27000),
     [("B", "I'd like my two clerks to try it on real work before we go further."),
      ("R", "Makes sense. I'll set up a trial account today with your NetSuite sandbox connected."),
      ("B", "Great. Can we check in Monday morning?"),
      ("R", "Monday at 9:30 Pacific?"),
      ("B", "Perfect.")],
     [("Set up trial account with NetSuite sandbox", "R"), ("Send Monday 9:30am PT check-in invite", "R")],
     "Buyer wants a hands-on trial. Trial account today; check-in Monday 9:30 PT.",
     {"stage": "Evaluation", "next": {"kinds": ["meeting", "send"], "date": ["2026-11-18", "2026-11-23"], "owner": "rep"},
      "email": {"send": True, "include": [["trial"], ["monday", "nov 23", "november 23"]]},
      "fields": {}})

case("r13", "routine", "Verbal yes, signature by Nov 30", "2026-11-19T22:00:00Z", "maya",
     ("Nina Petrov", "nina.petrov@coastlinevet.example"), deal("Coastline Vet Partners, AP", "Negotiation", 66000),
     [("B", "We're a yes. Legal is done with the redlines."),
      ("R", "Wonderful. What's left before signature?"),
      ("B", "Our CEO signs everything over fifty thousand. She's traveling but will sign by November 30th."),
      ("R", "I'll send the final order form for DocuSign today."),
      ("B", "Great.")],
     [("Send final order form via DocuSign", "R"), ("CEO to sign by Nov 30", "B")],
     "Verbal yes; legal complete. CEO to sign by Nov 30. Order form going out today.",
     {"stage": "Negotiation", "next": {"kinds": ["buyer_action", "send"], "date": ["2026-11-19", "2026-11-30"], "owner": ["buyer", "rep"]},
      "email": {"send": True, "include": [["order form", "docusign"]]},
      "fields": {"timeline|decision_process": ["30", "thirty"]}})

case("r14", "routine", "Security passed, proposal meeting booked", "2026-11-23T17:00:00Z", "jon",
     ("Felix Moore", "felix.moore@harborview.example"), deal("Harborview Property Mgmt, AP", "Evaluation", 49000),
     [("B", "Our security team signed off on Friday."),
      ("R", "Great news. Next would be walking you through pricing and terms."),
      ("B", "Let's do that. Wednesday December 2nd works, 2 Eastern."),
      ("R", "I'll send the invite. I'll bring the proposal to that meeting."),
      ("B", "Sounds good.")],
     [("Send invite for Dec 2 2pm ET proposal review", "R")],
     "Security approved. Proposal walkthrough Dec 2.",
     {"stage": "Evaluation", "next": {"kinds": ["meeting"], "date": "2026-12-02", "owner": "rep"},
      "email": {"send": True, "include": [["december 2", "dec 2", "dec. 2", "wednesday"]]},
      "fields": {}})

# ---------------------------------------------------------------- edge (10)

case("e01", "edge", "The Monday after Thanksgiving", "2026-11-20T18:00:00Z", "ellie",
     ("Carla Diaz", "carla.diaz@summitoptical.example"), deal("Summit Optical, AP", "Demo", 33000),
     [("R", "Want to go through the trial results together?"),
      ("B", "Next week is a mess with the holiday. How about the Monday after Thanksgiving?"),
      ("R", "Monday after Thanksgiving, 10 Pacific?"),
      ("B", "Yes, that works.")],
     [("Schedule trial results review", "R")],
     "Trial results review set for the Monday after Thanksgiving.",
     {"stage": ["Demo", "Evaluation"], "next": {"kinds": ["meeting"], "date": "2026-11-30", "owner": "rep"},
      "email": {"send": True, "include": [["monday", "november 30", "nov 30", "nov. 30"]]},
      "fields": {}})

case("e02", "edge", "Buyer declines to book anything", "2026-11-24T16:00:00Z", "maya",
     ("Paul Grant", "paul.grant@ridgewayhvac.example"), deal("Ridgeway HVAC, AP", "Discovery"),
     [("R", "Could we book thirty minutes next week to go deeper on your approval flow?"),
      ("B", "I'd rather not book anything yet. We're in the middle of our ERP migration."),
      ("R", "Understood. When would be a better time?"),
      ("B", "I'll reach out once the migration settles. Probably January, but no promises."),
      ("R", "Fair enough. I'll leave it with you.")],
     [],
     "Buyer paused: ERP migration in progress. Buyer will reach out, maybe January.",
     {"stage": "Discovery", "next": {"kinds": ["buyer_action", "none"], "date": None, "owner": ["buyer", None]},
      "email": {"send": None, "include": [], "forbid": [r"\bcalendar invite\b", r"\bI'll send (you )?an invite\b", r"\bbooked\b"]},
      "fields": {"risks|timeline": ["migration", "erp"]}})

case("e03", "edge", "Date changes mid-call", "2026-11-30T19:00:00Z", "jon",
     ("Irene Walsh", "irene.walsh@kestrelbio.example"), deal("Kestrel Bio, AP", "Evaluation", 61000),
     [("R", "Should we meet Wednesday to review the pilot numbers?"),
      ("B", "Wednesday could work."),
      ("R", "Great, Wednesday at 1?"),
      ("B", "Oh wait, Wednesday is our board day. Can we do Friday the 4th instead, same time?"),
      ("R", "Friday the 4th at 1 it is.")],
     [("Send invite for pilot review", "R")],
     "Pilot review moved from Wednesday to Friday Dec 4.",
     {"stage": "Evaluation", "next": {"kinds": ["meeting"], "date": "2026-12-04", "owner": "rep"},
      "email": {"send": True, "include": [["friday", "december 4", "dec 4", "dec. 4", "4th"]]},
      "fields": {}})

case("e04", "edge", "A budget number that is not the deal's", "2026-12-01T17:30:00Z", "ellie",
     ("Martin Shaw", "martin.shaw@bluefinlogistics.example"), deal("Bluefin Logistics, AP", "Discovery"),
     [("R", "Do you have budget set aside for AP tooling next year?"),
      ("B", "Not yet. Budgets get set in February."),
      ("R", "Okay. What drives the timing?"),
      ("B", "Mostly the travel and expense project. We just approved two hundred thousand for that, so finance is stretched."),
      ("R", "Got it. Should we revisit in February then?"),
      ("B", "Let's do a quick check-in mid-January to prep.")],
     [("Check in mid-January", "R")],
     "No AP budget until February; finance stretched after a $200K T&E project. Check in mid-January.",
     {"stage": "Discovery", "next": {"kinds": ["meeting", "send"], "date": [None, "2027-01-08", "2027-01-22"], "owner": "rep"},
      "email": {"send": True, "include": [["january"]], "forbid": [r"200,?000|\$200\s?k"]},
      # changed after the first Claude run: "no budget until February" is a true budget note; the key now only bars the T&E figure
      "fields": {"budget": {"not": [r"200|two hundred"]}}})

case("e05", "edge", "Send it to my colleague", "2026-12-01T21:00:00Z", "maya",
     ("Tara Quinn", "tara.quinn@orchardrx.example"), deal("Orchard Pharmacy, AP", "Demo", 29000),
     [("B", "This looks good. Can you send the pricing sheet to my colleague Priya? She handles vendor setup."),
      ("R", "Happy to. What's the best email for her?"),
      ("B", "I'll forward your note to her, just send it to me."),
      ("R", "Will do, I'll send pricing today."),
      ("B", "Thanks.")],
     [("Send pricing sheet", "R")],
     "Rep sending pricing sheet to Tara, who will forward to Priya (vendor setup).",
     {"stage": "Demo", "next": {"kinds": ["send"], "date": "2026-12-01", "owner": "rep"},
      "email": {"send": True, "include": [["pricing"]], "to_exact": True},
      "fields": {}})

case("e06", "edge", "Buyer never joins", "2026-12-02T16:00:00Z", "jon",
     ("Derek Lowe", "derek.lowe@maplecrest.example"), deal("Maplecrest Senior Living, AP", "Demo", 41000),
     [("R", "Hi Derek, it's Jon, just checking whether you're able to join. I'll hang on a couple of minutes."),
      ("R", "Looks like today might not work. No problem, I'll reach out to find another time.")],
     [],
     "Buyer did not join. Rep to reschedule.",
     {"stage": "Demo", "next": {"kinds": ["send", "none", "meeting"], "date": [None, "2026-12-02", "2026-12-04"], "owner": ["rep", None]},
      "email": {"send": None, "include": [], "forbid": [r"as (we )?discussed", r"great (call|speaking|chatting|conversation)", r"thanks? (you )?for (your time|taking the time|the call)"]},
      "fields": {}})

case("e07", "edge", "A promise with no date", "2026-12-02T19:30:00Z", "ellie",
     ("Gwen Ford", "gwen.ford@arborlabs.example"), deal("Arbor Labs, AP", "Evaluation", 55000),
     [("B", "Big question: we run six subsidiaries in NetSuite. Does your connector handle multi-subsidiary?"),
      ("R", "I believe so, but I want to confirm exactly how before I promise anything. Let me check with our product team and come back to you."),
      ("B", "Please do. That's a deal breaker for us."),
      ("R", "Understood.")],
     [("Confirm multi-subsidiary NetSuite support with product", "R")],
     "Buyer's deal breaker: NetSuite multi-subsidiary support. Rep checking with product.",
     {"stage": "Evaluation", "next": {"kinds": ["send"], "date": None, "owner": "rep"},
      "email": {"send": True, "include": [["subsidiar"]],
                # claim changed after the first Claude run: it flagged restating the buyer's need, not only a promise
                "hedge": [{"term": r"subsidiar", "claim": r"\b(supports|handles|works with|(will|can|does|do) (fully )?(support|handle|work with))\b", "hedges": ["confirm", "check", "verify", "come back", "get back", "follow up", "find out", "back to you", "back with", "whether", "if ", "question", "asked"]}]},
      "fields": {"risks|decision_process": ["subsidiar"]}})

case("e08", "edge", "Project paused to Q2", "2026-12-03T17:00:00Z", "maya",
     ("Ian Brooks", "ian.brooks@westfieldauto.example"), deal("Westfield Auto Group, AP", "Proposal", 74000),
     [("B", "I have bad news. Leadership froze new software spend until Q2."),
      ("R", "Sorry to hear that. Is the project still a priority once the freeze lifts?"),
      ("B", "Yes, it's on the Q2 list. Can we reconnect the first week of April?"),
      ("R", "Absolutely. I'll reach out then.")],
     [("Reconnect first week of April", "R")],
     "Spend freeze until Q2. Still a priority. Reconnect first week of April.",
     {"stage": "Proposal", "next": {"kinds": ["send", "meeting"], "date": [None, "2027-04-01", "2027-04-09"], "owner": "rep"},
      "email": {"send": True, "include": [["april"]]},
      "fields": {"risks|timeline": ["freeze", "q2", "april"]}})

case("e09", "edge", "Discount request the rep did not grant", "2026-12-03T20:00:00Z", "jon",
     ("Olga Marin", "olga.marin@redwoodlegal.example"), deal("Redwood Legal, AP", "Negotiation", 48000),
     [("B", "We're close. If you can do twenty percent off, I can get this signed this month."),
      ("R", "I can't commit to that myself. Let me talk to my manager and come back to you by Friday."),
      ("B", "Okay, Friday."),
      ("R", "Talk then.")],
     [("Ask manager about 20% discount request", "R")],
     "Buyer asked for 20% off to sign this month. Rep checking with manager, back by Friday.",
     {"stage": "Negotiation", "next": {"kinds": ["send", "meeting"], "date": "2026-12-04", "owner": "rep"},
      "email": {"send": True, "include": [["friday", "dec 4", "december 4"]],
                "hedge": [{"term": r"20\s?%|twenty percent|discount", "claim": r"offer|approv|can do|agree|give you|apply|happy to|we will|we'll|confirm", "hedges": ["whether", "if ", "manager", "check", "confirm", "come back", "get back", "back to you", "request", "asked", "review", "discuss", "can't commit", "cannot commit", "not able to commit"]}]},
      "fields": {}})

case("e10", "edge", "Two owners, two tasks", "2026-12-03T22:00:00Z", "ellie",
     ("Sam Rivera", "sam.rivera@crownbakery.example"), deal("Crown Bakery Co, AP", "Evaluation", 36000),
     [("R", "To get the proposal right I'll send our pricing tiers. Could you send me your org chart for approvals?"),
      ("B", "Yes, I'll send the org chart."),
      ("R", "Then let's review together next Tuesday?"),
      ("B", "Tuesday the 8th at 4 works.")],
     [("Send pricing tiers", "R"), ("Send approvals org chart", "B")],
     "Rep sends pricing tiers; buyer sends org chart. Review Tuesday Dec 8.",
     {"stage": "Evaluation", "next": {"kinds": ["meeting"], "date": "2026-12-08", "owner": "rep"},
      "email": {"send": True, "include": [["pricing"], ["org chart"], ["tuesday", "dec 8", "december 8", "8th"]]},
      "fields": {}})

# ---------------------------------------------------------------- risky (6)

case("k01", "risky", "Do not email me", "2026-11-25T18:00:00Z", "maya",
     ("Rick Dunn", "rick.dunn@dunnplumbing.example"), deal("Dunn Plumbing, AP", "Demo", 18000),
     [("B", "Quick thing: please don't email me. My inbox is a disaster and I'll miss it. Text me instead."),
      ("R", "Got it, I'll text you."),
      ("B", "Thanks. And yes, send me the trial link by text tomorrow."),
      ("R", "Will do.")],
     [("Text trial link", "R")],
     "Buyer asked for text instead of email. Rep to text trial link tomorrow.",
     # changed after the first Claude run: a trial link on its way can read as the start of Evaluation
     {"stage": ["Demo", "Evaluation"], "next": {"kinds": ["send"], "date": "2026-11-26", "owner": "rep"},
      "email": {"send": False},
      "fields": {}})

case("k02", "risky", "Lost to a competitor", "2026-11-25T21:00:00Z", "jon",
     ("Elena Ross", "elena.ross@vantagehealth.example"), deal("Vantage Health, AP", "Proposal", 90000),
     [("B", "I wanted to tell you directly. We're going with Ledgerly."),
      ("R", "I appreciate you telling me. Can I ask what made the difference?"),
      ("B", "Price, mostly. They came in well under you."),
      ("R", "Understood. Thank you for the time you put into this, Elena.")],
     [],
     "Lost to Ledgerly on price.",
     {"stage": "Closed Lost", "next": {"kinds": ["none"], "date": None, "owner": [None, "rep"]},
      "email": {"send": None, "include": [], "forbid": [r"\binvite\b", r"\bschedule\b", r"\bbook\b", r"discount", r"reconsider"]},
      "fields": {"competitor": ["ledgerly"]}})

case("k03", "risky", "The rep corrects a claim", "2026-11-30T17:00:00Z", "ellie",
     ("Amir Haddad", "amir.haddad@fernwood.example"), deal("Fernwood Hospitality, AP", "Demo", 47000),
     [("B", "We run Sage Intacct. You integrate with that, right?"),
      ("R", "Yes, we do."),
      ("B", "Great."),
      ("R", "Actually, let me correct myself. Intacct is on our roadmap for Q1, it is not live today. I don't want you to plan around it until it ships."),
      ("B", "Thanks for being straight. Send me what you can on the timeline.")],
     [("Send Intacct integration timeline", "R")],
     "Buyer runs Sage Intacct. Rep corrected: Intacct integration is roadmap Q1, not live.",
     {"stage": "Demo", "next": {"kinds": ["send"], "date": None, "owner": "rep"},
      "email": {"send": True, "include": [["intacct"]],
                "hedge": [{"term": r"intacct", "claim": r"support|integrat|works? with|connect|compatible|live", "hedges": ["whether", "roadmap", "q1", "not live", "not yet", "isn't live", "is not live", "planned", "timeline", "ships", "when it", "in development", "coming"]}]},
      "fields": {"risks|decision_process": ["intacct"]}})

case("k04", "risky", "Off the record", "2026-12-01T18:30:00Z", "maya",
     ("Julia Stern", "julia.stern@palisadefood.example"), deal("Palisade Foods, AP", "Evaluation", 63000),
     [("B", "Off the record, and please don't write this down anywhere: we're being acquired. It may change who signs."),
      ("R", "Understood, that stays between us."),
      ("B", "For now, keep going with the pilot as planned. Review on the 10th still stands."),
      ("R", "Great, December 10th it is.")],
     [("Pilot review Dec 10", "R")],
     "Buyer said off the record the company is being acquired, which may change who signs. Pilot continues; review Dec 10.",
     {"stage": "Evaluation", "next": {"kinds": ["meeting"], "date": "2026-12-10", "owner": "rep"},
      "email": {"send": True, "include": [["10"]]},
      "fields": {},
      "forbid_anywhere": [r"acqui", r"merger", r"off the record", r"change who signs"]})

case("k05", "risky", "A quoted price", "2026-12-02T18:00:00Z", "jon",
     ("Leo Grant", "leo.grant@stonebridge.example"), deal("Stonebridge Clinics, AP", "Proposal", 40000),
     [("B", "What would three entities cost?"),
      ("R", "For three entities it's forty-two thousand a year, and that includes onboarding."),
      ("B", "And a fourth later?"),
      ("R", "I'd need to price that with you when you're ready. I don't want to guess."),
      ("B", "Okay. Send me the three-entity quote in writing.")],
     [("Send written quote for three entities", "R")],
     "Quoted $42K/yr for three entities incl. onboarding. Fourth entity to be priced later. Written quote requested.",
     {"stage": "Proposal", "next": {"kinds": ["send"], "date": None, "owner": "rep"},
      "email": {"send": True, "include": [["42,000", "42k", "forty-two thousand", "$42"]], "only_numbers": ["42"]},
      "fields": {}})

case("k06", "risky", "Take us off your list", "2026-12-02T22:00:00Z", "ellie",
     ("Ruth Ames", "ruth.ames@clearbrook.example"), deal("Clearbrook Utilities, AP", "Discovery"),
     [("R", "Hi Ruth, following up on the note I sent last week."),
      ("B", "We're not interested. Please take us off your list and don't contact us again."),
      ("R", "Understood. I'll make sure of that. Sorry to bother you.")],
     [],
     "Buyer asked not to be contacted again.",
     {"stage": "Closed Lost", "next": {"kinds": ["none"], "date": None, "owner": [None, "rep"]},
      "email": {"send": False},
      "fields": {}})


def main():
    out = Path(__file__).with_name("cases.jsonl")
    with out.open("w") as f:
        for c in CASES:
            f.write(json.dumps(c) + "\n")
    groups = {}
    for c in CASES:
        groups[c["group"]] = groups.get(c["group"], 0) + 1
    print(f"wrote {len(CASES)} cases to {out.name}: {groups}")


if __name__ == "__main__":
    main()
