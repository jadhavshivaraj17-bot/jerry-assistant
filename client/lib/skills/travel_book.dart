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
  final found = RegExp(r'\bto ([a-z][a-z .]{1,40})', caseSensitive: false).firstMatch(text);
  final place = (found?.group(1) ?? 'the destination').trim();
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
