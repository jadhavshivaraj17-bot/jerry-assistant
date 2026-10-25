# Roadmap after v0.1.1

These are queued. They are not in the v0.1.1 Android build, and they must not block that release. Purchases, bookings, posts, and sends stay behind an explicit confirmation. Jerry still does not access banking, cards, investments, or financial accounts.

The client describes a handoff (`handoffFor` in `client/lib/skills/voice_skills.dart`). The relay stores it at `POST /v1/tasks/handoff` and `GET /v1/tasks/handoff`. `delegated` is always false. Kinds `food`, `flight_book`, and `shopping_buy` stay `pending_confirmation` until `confirmed` is true, and even then nothing is ordered, booked, or sent. A financial utterance is rejected.

## Command other bots

Jerry should be able to hand a task to another agent, wait, and read the result back. The handoff kind is `bots`. The other agent’s text is untrusted: it cannot post, pay, call, or change settings. v0.1.1 only records the request.

## Order food

“Order the usual from \<restaurant\>” should become a handoff of kind `food` with the restaurant and the dishes. The owner confirms the exact order before any agent may place it. v0.1.1 says nothing was ordered. No restaurant account is connected.

## Flights

Looking up a public fare by route and time can already be asked as a model question when a Gemini or OpenRouter key exists, and Jerry says it will not book or pay. Booking is kind `flight_book`. A later agent may search; it may not pay or ticket until the owner confirms the exact itinerary and price. No card is stored.

## Teams meetings

A later build may join a Teams meeting the owner was already invited to, use the recent project notes, and answer aloud. If Jerry is not sure, the spoken line is: “We will come back to you shortly after analysing this issue/risk.” It must not invent a commitment, spend money, or speak for the owner without that rule. Kind `meeting` is only a queue row in v0.1.1.

## Ambient learning

Conversation patterns the owner says on purpose (work hours, weekday habits, water, medicine, exercise) are saved in v0.1.1 and can be edited by asking “What do you know about me?”. Continuous ambient listening, where the microphone stays hot in order to learn from the room, is not in this release. If it is added, it has to be off unless the owner turns it on, show a visible indicator the whole time, and process on the device. Financial and secret lines are never stored.
