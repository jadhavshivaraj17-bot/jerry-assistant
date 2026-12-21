import '../skills/voice_skills.dart';
import 'oauth.dart';

/// A suggested reply stays in the app. There is no send action.
class InboxSuggestion {
  const InboxSuggestion({
    required this.speech,
    required this.drafts,
    required this.connectUrl,
    required this.needsConfirmation,
  });

  final String speech;
  final List<String> drafts;
  final String connectUrl;
  final bool needsConfirmation;

  bool get sends => false;
}

InboxSuggestion suggestInbox(List<MailNote> inbox, {String method = 'graph'}) {
  final drafts = mailDrafts(inbox);
  final graph = method != 'imap';
  return InboxSuggestion(
    speech: triageSpeech(inbox),
    drafts: drafts,
    connectUrl: graph ? 'https://login.microsoft.com/device' : 'imap://localhost',
    needsConfirmation: drafts.isNotEmpty,
  );
}
