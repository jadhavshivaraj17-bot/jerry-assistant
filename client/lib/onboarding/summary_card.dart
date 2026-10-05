import 'package:flutter/material.dart';

import 'controller.dart';

class SummaryCard extends StatelessWidget {
  const SummaryCard({super.key, required this.snapshot});

  final OnboardingSnapshot snapshot;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final name = snapshot.assistantName ?? 'Not chosen yet';
    final user = snapshot.userName;
    return Semantics(
      container: true,
      label: 'Setup summary. Assistant $name.',
      child: Card(
        key: const Key('summary-card'),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('Setup summary', style: text.titleLarge),
              const SizedBox(height: 12),
              _Row(label: 'Assistant', value: name),
              _Row(label: "What I'll call you", value: user == null || user.isEmpty ? 'You can add this later' : user),
              _Row(label: 'Wake phrase', value: snapshot.wakePhrase ?? 'Hey $name'),
              if (snapshot.pronunciation != null && snapshot.pronunciation!.isNotEmpty)
                _Row(label: 'Pronounced', value: snapshot.pronunciation!),
              _Row(
                label: 'Style',
                value: snapshot.personality.isEmpty ? 'Not chosen yet' : snapshot.personality.join(', '),
              ),
              _Row(
                label: 'Voice',
                value:
                    '${snapshot.voiceLabel}, ${snapshot.tone}, ${snapshot.responseLength} replies. Speed ${snapshot.speed.toStringAsFixed(1)}.',
              ),
              _Row(
                label: 'Devices',
                value: snapshot.devices.isEmpty ? 'None selected' : snapshot.devices.join(', '),
              ),
              _Row(
                label: 'Relay',
                value: snapshot.relayMode == 'hosted'
                    ? 'JERRY cloud'
                    : snapshot.relayMode == 'self_hosted'
                    ? 'On my own machine'
                    : 'Not chosen yet',
              ),
              _Row(label: 'Messages', value: _permission('messages')),
              _Row(label: 'Notifications', value: _permission('notifications')),
              _Row(label: 'Files', value: _permission('files')),
              _Row(label: 'Microphone', value: _permission('microphone')),
              const SizedBox(height: 8),
              Text(
                'The assistant id is issued by the service when this device connects. The name above is the one you chose.',
                style: text.bodySmall,
              ),
            ],
          ),
        ),
      ),
    );
  }

  String _permission(String key) {
    final level = snapshot.permissions[key] ?? 'ask';
    switch (level) {
      case 'later':
        return 'Later';
      case 'confirm':
        return 'Confirm first';
      case 'allow':
        return 'Allow';
      case 'deny':
        return "Don't allow";
      default:
        return 'Ask each time';
    }
  }
}

class _Row extends StatelessWidget {
  const _Row({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 132,
            child: Text(label, style: Theme.of(context).textTheme.labelLarge),
          ),
          Expanded(child: Text(value)),
        ],
      ),
    );
  }
}
