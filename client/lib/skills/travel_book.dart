import '../security/guards.dart';
import 'voice_skills.dart';

class TripPlan {
  const TripPlan({
    required this.speech,
    required this.flightUrl,
    required this.hotelUrl,
    required this.reminders,
    required this.stopsAtPayment,
    required this.entersCard,
    required this.needsConfirmation,
    required this.refused,
  });

  final String speech;
  final String flightUrl;
  final String hotelUrl;
  final List<DateTime> reminders;
  final bool stopsAtPayment;
  final bool entersCard;
  final bool needsConfirmation;
  final bool refused;
}

String tripPlace(String text) {
  final found = RegExp(r"\b(?:to|in)\s+([A-Za-z][A-Za-z .'-]{0,48})", caseSensitive: false).firstMatch(text);
  final source = found?.group(1) ?? text;
  final cut = source.split(
    RegExp(
      r'\b(?:and|book|books|flight|flights|hotel|hotels|on|next|this|tomorrow|today|tonight|week|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b',
      caseSensitive: false,
    ),
  ).first;
  final place = cut.trim().replaceAll(RegExp(r'[.\s]+$'), '');
  return place.isEmpty ? 'the destination' : place;
}

TripPlan planTrip(String text, {DateTime? now}) {
  final refused = financialRefusal(text) ?? (secretKind(text) == null ? null : financialRefusalSpeech);
  if (refused != null) {
    return TripPlan(
      speech: refused,
      flightUrl: '',
      hotelUrl: '',
      reminders: const [],
      stopsAtPayment: true,
      entersCard: false,
      needsConfirmation: false,
      refused: true,
    );
  }
  final place = tripPlace(text);
  final booking = text.toLowerCase().contains('book');
  return TripPlan(
    speech: booking
        ? 'I can open the booking page for $place and fill the trip details. I stop at payment. You take the card from there.'
        : 'I can plan $place. Flights and hotels stay as links, and I will remind you twice a day. I never enter a card.',
    flightUrl: 'https://www.google.com/travel/flights?q=${Uri.encodeComponent(place)}',
    hotelUrl: 'https://www.google.com/travel/hotels?q=${Uri.encodeComponent(place)}',
    reminders: twiceDaily(now ?? DateTime.now()),
    stopsAtPayment: true,
    entersCard: false,
    needsConfirmation: booking,
    refused: false,
  );
}
