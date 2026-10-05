import 'package:flutter/material.dart';

import 'controller.dart';
import 'onboarding_copy.dart';
import 'summary_card.dart';

class OnboardingFlow extends StatefulWidget {
  const OnboardingFlow({
    super.key,
    required this.controller,
    required this.onHome,
  });

  final DemoOnboarding controller;
  final VoidCallback onHome;

  @override
  State<OnboardingFlow> createState() => _OnboardingFlowState();
}

class _OnboardingFlowState extends State<OnboardingFlow> {
  final _utterance = TextEditingController();
  final _userName = TextEditingController();

  @override
  void dispose() {
    _utterance.dispose();
    _userName.dispose();
    super.dispose();
  }

  void _refresh() => setState(() {});

  @override
  Widget build(BuildContext context) {
    final snapshot = widget.controller.snapshot;
    final text = Theme.of(context).textTheme;
    final progress = snapshot.step == 'ready'
        ? 'All set'
        : 'Step ${snapshot.stepIndex + 1} of ${snapshot.stepCount}';
    return Scaffold(
      appBar: AppBar(title: const Text('JERRY')),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 560),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
              children: [
                Semantics(
                  header: true,
                  child: Text(progress, style: text.labelLarge),
                ),
                const SizedBox(height: 8),
                Text(
                  snapshot.prompt,
                  key: const Key('onboarding-prompt'),
                  style: text.headlineSmall,
                ),
                if (snapshot.reply != null) ...[
                  const SizedBox(height: 12),
                  Semantics(
                    liveRegion: true,
                    child: Text(snapshot.reply!, key: const Key('onboarding-reply'), style: text.titleMedium),
                  ),
                ],
                if (snapshot.error != null) ...[
                  const SizedBox(height: 12),
                  Semantics(
                    liveRegion: true,
                    child: Text(
                      snapshot.error!,
                      key: const Key('onboarding-error'),
                      style: text.bodyLarge?.copyWith(color: Theme.of(context).colorScheme.error),
                    ),
                  ),
                ],
                const SizedBox(height: 20),
                _StepBody(
                  snapshot: snapshot,
                  controller: widget.controller,
                  utterance: _utterance,
                  userName: _userName,
                  onChanged: _refresh,
                  onHome: widget.onHome,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _StepBody extends StatelessWidget {
  const _StepBody({
    required this.snapshot,
    required this.controller,
    required this.utterance,
    required this.userName,
    required this.onChanged,
    required this.onHome,
  });

  final OnboardingSnapshot snapshot;
  final DemoOnboarding controller;
  final TextEditingController utterance;
  final TextEditingController userName;
  final VoidCallback onChanged;
  final VoidCallback onHome;

  @override
  Widget build(BuildContext context) {
    switch (snapshot.step) {
      case 'welcome':
        return _Welcome(controller: controller, onChanged: onChanged);
      case 'personality':
        return _Personality(controller: controller, snapshot: snapshot, onChanged: onChanged);
      case 'ai_name_proposal':
      case 'name_confirm':
        return _NameStep(
          controller: controller,
          snapshot: snapshot,
          utterance: utterance,
          onChanged: onChanged,
        );
      case 'user_name':
        return _UserName(controller: controller, field: userName, onChanged: onChanged);
      case 'voice':
        return _Voice(controller: controller, onChanged: onChanged);
      case 'devices':
        return _Devices(controller: controller, snapshot: snapshot, onChanged: onChanged);
      case 'permissions':
        return _Permissions(controller: controller, snapshot: snapshot, onChanged: onChanged);
      case 'summary':
        return _SummaryStep(controller: controller, snapshot: snapshot, onChanged: onChanged);
      case 'ready':
        return _Ready(snapshot: snapshot, onHome: onHome);
      default:
        return const SizedBox.shrink();
    }
  }
}

class _Welcome extends StatelessWidget {
  const _Welcome({required this.controller, required this.onChanged});

  final DemoOnboarding controller;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          'Text is enough for this setup. Voice comes in a later update.',
          style: Theme.of(context).textTheme.bodyLarge,
        ),
        const SizedBox(height: 16),
        _Primary(
          label: 'Set up step by step',
          onPressed: () {
            controller.chooseVariant('full');
            onChanged();
          },
        ),
        const SizedBox(height: 8),
        _Secondary(
          label: 'Shorter setup',
          onPressed: () {
            controller.chooseVariant('commercial');
            onChanged();
          },
        ),
        const SizedBox(height: 4),
        Text(
          'Seven steps. Voice and device choice wait, and the summary shows the defaults.',
          style: Theme.of(context).textTheme.bodyMedium,
        ),
        const SizedBox(height: 12),
        _Secondary(
          label: 'Quick setup',
          onPressed: () {
            controller.quickSetup();
            onChanged();
          },
        ),
        const SizedBox(height: 4),
        Text(
          'Friendly style, a suggested name, and quiet permissions. You still see the summary before anything is finished.',
          style: Theme.of(context).textTheme.bodyMedium,
        ),
      ],
    );
  }
}

class _Personality extends StatelessWidget {
  const _Personality({required this.controller, required this.snapshot, required this.onChanged});

  final DemoOnboarding controller;
  final OnboardingSnapshot snapshot;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            for (final name in OnboardingCopy.personalities)
              FilterChip(
                label: Text(name),
                selected: snapshot.personality.contains(name),
                onSelected: (_) {
                  controller.togglePersonality(name);
                  onChanged();
                },
              ),
          ],
        ),
        const SizedBox(height: 16),
        _Primary(
          label: 'Continue',
          onPressed: () {
            controller.continuePersonality();
            onChanged();
          },
        ),
        _Back(controller: controller, onChanged: onChanged),
      ],
    );
  }
}

class _NameStep extends StatelessWidget {
  const _NameStep({
    required this.controller,
    required this.snapshot,
    required this.utterance,
    required this.onChanged,
  });

  final DemoOnboarding controller;
  final OnboardingSnapshot snapshot;
  final TextEditingController utterance;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    final proposal = snapshot.proposal ?? '';
    final confirming = snapshot.step == 'name_confirm';
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(proposal, style: Theme.of(context).textTheme.displaySmall),
        const SizedBox(height: 16),
        if (!confirming)
          _Primary(
            label: 'Use $proposal',
            onPressed: () {
              controller.useProposed();
              onChanged();
            },
          ),
        if (confirming)
          _Primary(
            label: 'Yes, $proposal it is',
            onPressed: () {
              controller.confirmProposed();
              onChanged();
            },
          ),
        const SizedBox(height: 8),
        _Secondary(
          label: 'Choose another',
          onPressed: () {
            controller.chooseAnother();
            utterance.clear();
            onChanged();
          },
        ),
        const SizedBox(height: 16),
        TextField(
          key: const Key('assistant-utterance'),
          controller: utterance,
          textInputAction: TextInputAction.done,
          autofocus: confirming,
          decoration: const InputDecoration(
            labelText: 'Or say it in a sentence',
            helperText: 'For example: Nova it is.',
            border: OutlineInputBorder(),
          ),
          onSubmitted: (_) => _send(),
        ),
        const SizedBox(height: 8),
        _Secondary(label: 'Send', onPressed: _send),
        _Back(controller: controller, onChanged: onChanged),
      ],
    );
  }

  void _send() {
    controller.submitUtterance(utterance.text);
    utterance.clear();
    onChanged();
  }
}

class _UserName extends StatelessWidget {
  const _UserName({required this.controller, required this.field, required this.onChanged});

  final DemoOnboarding controller;
  final TextEditingController field;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        TextField(
          key: const Key('user-name-field'),
          controller: field,
          autofocus: true,
          textInputAction: TextInputAction.done,
          decoration: const InputDecoration(
            labelText: 'What would you like me to call you?',
            border: OutlineInputBorder(),
          ),
          onSubmitted: (_) => _save(),
        ),
        const SizedBox(height: 12),
        _Primary(label: 'Continue', onPressed: _save),
        _Back(controller: controller, onChanged: onChanged),
      ],
    );
  }

  void _save() {
    controller.setUserName(field.text);
    onChanged();
  }
}

class _Voice extends StatelessWidget {
  const _Voice({required this.controller, required this.onChanged});

  final DemoOnboarding controller;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          'Nothing is played out loud in this build.',
          style: Theme.of(context).textTheme.bodyLarge,
        ),
        const SizedBox(height: 8),
        for (final entry in OnboardingCopy.voiceLabels.entries)
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: _Secondary(
              label: 'Use ${entry.value}',
              onPressed: () {
                controller.setVoice(entry.key);
                onChanged();
              },
            ),
          ),
        _Back(controller: controller, onChanged: onChanged),
      ],
    );
  }
}

class _Devices extends StatelessWidget {
  const _Devices({required this.controller, required this.snapshot, required this.onChanged});

  final DemoOnboarding controller;
  final OnboardingSnapshot snapshot;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final name in const ['Phone', 'Laptop'])
          CheckboxListTile(
            value: snapshot.devices.contains(name),
            onChanged: (_) {
              controller.toggleDevice(name);
              onChanged();
            },
            title: Text(name),
            contentPadding: EdgeInsets.zero,
            controlAffinity: ListTileControlAffinity.leading,
          ),
        const SizedBox(height: 8),
        _Primary(
          label: 'Continue',
          onPressed: () {
            controller.continueDevices();
            onChanged();
          },
        ),
        _Back(controller: controller, onChanged: onChanged),
      ],
    );
  }
}

class _Permissions extends StatelessWidget {
  const _Permissions({required this.controller, required this.snapshot, required this.onChanged});

  final DemoOnboarding controller;
  final OnboardingSnapshot snapshot;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _PermissionChoice(
          title: 'Messages',
          levels: const {'confirm': 'Confirm first', 'ask': 'Ask each time', 'deny': "Don't allow"},
          selected: snapshot.permissions['messages'] ?? 'confirm',
          onSelected: (level) {
            controller.setPermission('messages', level);
            onChanged();
          },
        ),
        _PermissionChoice(
          title: 'Notifications',
          levels: const {'ask': 'Ask each time', 'allow': 'Allow', 'deny': "Don't allow"},
          selected: snapshot.permissions['notifications'] ?? 'ask',
          onSelected: (level) {
            controller.setPermission('notifications', level);
            onChanged();
          },
        ),
        _PermissionChoice(
          title: 'Files',
          levels: const {'ask': 'Ask each time', 'allow': 'Allow', 'deny': "Don't allow"},
          selected: snapshot.permissions['files'] ?? 'ask',
          onSelected: (level) {
            controller.setPermission('files', level);
            onChanged();
          },
        ),
        const ListTile(
          contentPadding: EdgeInsets.zero,
          title: Text('Microphone'),
          subtitle: Text('Later. Voice setup is a future update, so this stays off.'),
        ),
        _Primary(
          label: 'Continue',
          onPressed: () {
            controller.continuePermissions();
            onChanged();
          },
        ),
        _Back(controller: controller, onChanged: onChanged),
      ],
    );
  }
}

class _PermissionChoice extends StatelessWidget {
  const _PermissionChoice({
    required this.title,
    required this.levels,
    required this.selected,
    required this.onSelected,
  });

  final String title;
  final Map<String, String> levels;
  final String selected;
  final ValueChanged<String> onSelected;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 6),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final entry in levels.entries)
                ChoiceChip(
                  label: Text(entry.value),
                  selected: selected == entry.key,
                  onSelected: (_) => onSelected(entry.key),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

class _SummaryStep extends StatelessWidget {
  const _SummaryStep({required this.controller, required this.snapshot, required this.onChanged});

  final DemoOnboarding controller;
  final OnboardingSnapshot snapshot;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SummaryCard(snapshot: snapshot),
        const SizedBox(height: 16),
        _Primary(
          label: 'Looks right',
          onPressed: () {
            controller.finish();
            onChanged();
          },
        ),
        _Back(controller: controller, onChanged: onChanged),
      ],
    );
  }
}

class _Ready extends StatelessWidget {
  const _Ready({required this.snapshot, required this.onHome});

  final OnboardingSnapshot snapshot;
  final VoidCallback onHome;

  @override
  Widget build(BuildContext context) {
    final greeting = snapshot.userName == null
        ? null
        : OnboardingCopy.introduced(snapshot.userName!, snapshot.assistantName ?? '');
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (greeting != null) Text(greeting, style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 12),
        SummaryCard(snapshot: snapshot),
        const SizedBox(height: 16),
        _Primary(label: 'Go to home', onPressed: onHome),
      ],
    );
  }
}

class _Back extends StatelessWidget {
  const _Back({required this.controller, required this.onChanged});

  final DemoOnboarding controller;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    return Align(
      alignment: Alignment.centerLeft,
      child: TextButton(
        onPressed: () {
          controller.back();
          onChanged();
        },
        child: const Text('Back'),
      ),
    );
  }
}

class _Primary extends StatelessWidget {
  const _Primary({required this.label, required this.onPressed});

  final String label;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    return FilledButton(
      style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
      onPressed: onPressed,
      child: Text(label),
    );
  }
}

class _Secondary extends StatelessWidget {
  const _Secondary({required this.label, required this.onPressed});

  final String label;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    return OutlinedButton(
      style: OutlinedButton.styleFrom(minimumSize: const Size.fromHeight(48)),
      onPressed: onPressed,
      child: Text(label),
    );
  }
}
