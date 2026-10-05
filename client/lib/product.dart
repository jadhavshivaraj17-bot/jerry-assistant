/// Product wordmark. This is the app, not the assistant's personal name.
const String productName = 'JERRY';

/// Builds must not bake in a display name. Each person chooses one at setup.
const bool assistantDisplayNameIsHardcoded = false;

/// Shown only after the person chooses the JERRY cloud. This host is not assumed.
const String hostedRelayUrl = 'https://relay.jerry.app';

/// Shown only after the person chooses a relay on their own machine.
const String selfHostedRelayUrl = 'http://127.0.0.1:8787';
