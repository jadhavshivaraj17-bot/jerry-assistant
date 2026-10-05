import 'package:flutter/material.dart';

import '../api/jerry_api.dart';

class PilotScreen extends StatefulWidget {
  const PilotScreen({super.key, required this.api, required this.session});

  final JerryApi api;
  final AccountSession session;

  @override
  State<PilotScreen> createState() => _PilotScreenState();
}

class _PilotScreenState extends State<PilotScreen> {
  final _cv = TextEditingController();
  final _apply = TextEditingController();
  final _autoWord = TextEditingController();
  final _post = TextEditingController();
  final _call = TextEditingController();
  final _recordWord = TextEditingController();
  final _buy = TextEditingController();
  final _company = TextEditingController();
  final _number = TextEditingController();
  final _goal = TextEditingController();
  final _limit = TextEditingController();
  var _auto = false;
  var _browser = false;
  var _recording = false;
  var _spend = 0;
  final _accounts = {'instagram': false, 'linkedin': false, 'youtube': false};
  String? _status;
  String? _error;
  String? _brandId;
  String? _postId;

  static const _warning =
      "LinkedIn's terms restrict automated applying. JERRY prepares the application and opens it for you to submit. Full auto-submit stays off until you turn it on.";

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _cv.dispose();
    _apply.dispose();
    _autoWord.dispose();
    _post.dispose();
    _call.dispose();
    _recordWord.dispose();
    _buy.dispose();
    _company.dispose();
    _number.dispose();
    _goal.dispose();
    _limit.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final state = await widget.api.pilotState(widget.session);
      if (!mounted) {
        return;
      }
      setState(() {
        _auto = state['auto_apply'] == true;
        _browser = state['browser_automation'] == true;
        _recording = state['recording_opt_in'] == true;
        _spend = (state['spend_limit_cents'] as num?)?.toInt() ?? 0;
      });
    } on ApiException catch (error) {
      if (mounted) {
        setState(() => _error = error.message);
      }
    }
  }

  Future<void> _run(Future<Map<String, dynamic>> action, {String? speak}) async {
    try {
      final result = await action;
      if (!mounted) {
        return;
      }
      setState(() {
        _status = speak ?? result['status']?.toString() ?? result['body']?.toString() ?? 'Saved. Nothing was posted, sent, called, or bought.';
        _error = null;
      });
    } on ApiException catch (error) {
      if (mounted) {
        setState(() => _error = error.message);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: const Text('Pilot')),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 640),
            child: SingleChildScrollView(
              key: const Key('pilot-list'),
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 32),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    'JERRY can prepare a job application, a post, a call, or an order. Nothing is sent until you type the word for that step.',
                    style: text.bodyMedium,
                  ),
                  const SizedBox(height: 12),
                  Text('Jobs', style: text.titleMedium),
                  Text(_warning, key: const Key('pilot-warning'), style: text.bodyMedium),
                  const SizedBox(height: 8),
                  TextField(
                    key: const Key('pilot-cv'),
                    controller: _cv,
                    minLines: 2,
                    maxLines: 4,
                    decoration: const InputDecoration(
                      labelText: 'CV',
                      hintText: 'Paste your CV. This starts empty.',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton(
                    key: const Key('pilot-save-cv'),
                    onPressed: () => _run(widget.api.pilotAct(widget.session, method: 'POST', path: '/v1/pilot/cv', body: {'text': _cv.text}), speak: 'CV saved. Nothing was sent.'),
                    child: const Text('Save CV'),
                  ),
                  SwitchListTile(
                    key: const Key('pilot-auto'),
                    contentPadding: EdgeInsets.zero,
                    title: const Text('Full auto-submit'),
                    subtitle: const Text('Off. Each application still needs APPLY. LinkedIn restricts automated applying.'),
                    value: _auto,
                    onChanged: (value) async {
                      try {
                        final result = await widget.api.pilotAct(
                          widget.session,
                          method: 'POST',
                          path: '/v1/pilot/auto-apply',
                          body: {'enabled': value, 'confirmation': _autoWord.text},
                        );
                        if (!mounted) {
                          return;
                        }
                        setState(() {
                          _auto = result['auto_apply'] == true;
                          _error = null;
                        });
                      } on ApiException catch (error) {
                        if (mounted) {
                          setState(() {
                            _auto = false;
                            _error = error.message;
                          });
                        }
                      }
                    },
                  ),
                  TextField(
                    key: const Key('pilot-auto-confirm'),
                    controller: _autoWord,
                    decoration: const InputDecoration(labelText: 'Type AUTO to allow auto-submit', border: OutlineInputBorder()),
                  ),
                  SwitchListTile(
                    key: const Key('pilot-browser'),
                    contentPadding: EdgeInsets.zero,
                    title: const Text('Open the application on this device'),
                    subtitle: const Text('Off. This does not apply for you. It only prepares a handoff on your device.'),
                    value: _browser,
                    onChanged: (value) async {
                      try {
                        final result = await widget.api.pilotAct(
                          widget.session,
                          method: 'POST',
                          path: '/v1/pilot/browser',
                          body: {'enabled': value},
                        );
                        if (mounted) {
                          setState(() => _browser = result['browser_automation'] == true);
                        }
                      } on ApiException catch (error) {
                        if (mounted) {
                          setState(() => _error = error.message);
                        }
                      }
                    },
                  ),
                  TextField(
                    key: const Key('pilot-apply-confirm'),
                    controller: _apply,
                    decoration: const InputDecoration(labelText: 'Type APPLY to send this application', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 8),
                  FilledButton(
                    key: const Key('pilot-apply'),
                    onPressed: () => _run(widget.api.pilotApply(widget.session, confirmation: _apply.text, cv: _cv.text)),
                    child: const Text('Apply'),
                  ),
                  const SizedBox(height: 16),
                  Text('Brand and posts', style: text.titleMedium),
                  Text(
                    'Instagram, LinkedIn, and YouTube connect on this device. The token stays here. A post waits in this queue until you type POST.',
                    style: text.bodyMedium,
                  ),
                  TextField(
                    key: const Key('pilot-company'),
                    controller: _company,
                    decoration: const InputDecoration(labelText: 'Company', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton(
                    key: const Key('pilot-brand'),
                    onPressed: () async {
                      try {
                        final brand = await widget.api.pilotAct(
                          widget.session,
                          method: 'POST',
                          path: '/v1/pilot/brand',
                          body: {'company': _company.text},
                        );
                        _brandId = brand['id']?.toString();
                        if (mounted) {
                          setState(() {
                            _status = 'Brand kit saved. Nothing was published.';
                            _error = null;
                          });
                        }
                      } on ApiException catch (error) {
                        if (mounted) {
                          setState(() => _error = error.message);
                        }
                      }
                    },
                    child: const Text('Save brand kit'),
                  ),
                  OutlinedButton(
                    key: const Key('pilot-plan'),
                    onPressed: () async {
                      final brandId = _brandId;
                      if (brandId == null) {
                        setState(() => _error = 'Save a brand kit first. Nothing was published.');
                        return;
                      }
                      try {
                        final planned = await widget.api.pilotAct(widget.session, method: 'POST', path: '/v1/pilot/brand/$brandId/posts');
                        final posts = (planned['posts'] as List?) ?? const [];
                        _postId = posts.isEmpty ? null : (posts.first as Map)['id']?.toString();
                        if (mounted) {
                          setState(() {
                            _status = 'Draft posts are in the queue. Nothing was published.';
                            _error = null;
                          });
                        }
                      } on ApiException catch (error) {
                        if (mounted) {
                          setState(() => _error = error.message);
                        }
                      }
                    },
                    child: const Text('Plan today’s posts'),
                  ),
                  for (final network in _accounts.keys)
                    SwitchListTile(
                      key: Key('account-$network'),
                      contentPadding: EdgeInsets.zero,
                      title: Text(network[0].toUpperCase() + network.substring(1)),
                      subtitle: const Text('Off. OAuth finishes on this device. No token is stored on the relay.'),
                      value: _accounts[network] == true,
                      onChanged: (value) async {
                        if (!value) {
                          setState(() => _accounts[network] = false);
                          return;
                        }
                        try {
                          final row = await widget.api.pilotAct(
                            widget.session,
                            method: 'POST',
                            path: '/v1/pilot/accounts',
                            body: {'provider': network, 'label': _company.text},
                          );
                          if (mounted) {
                            final payload = row['payload'];
                            final stored = payload is Map && payload['token_stored'] == true;
                            setState(() => _accounts[network] = row['status'] == 'device' && !stored);
                          }
                        } on ApiException catch (error) {
                          if (mounted) {
                            setState(() => _error = error.message);
                          }
                        }
                      },
                    ),
                  TextField(
                    key: const Key('pilot-post-confirm'),
                    controller: _post,
                    decoration: const InputDecoration(labelText: 'Type POST to publish the next draft', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 8),
                  FilledButton(
                    key: const Key('pilot-publish'),
                    onPressed: () {
                      final postId = _postId;
                      if (postId == null) {
                        setState(() => _error = 'Plan a post first. Nothing was published.');
                        return;
                      }
                      _run(
                        widget.api.pilotAct(
                          widget.session,
                          method: 'POST',
                          path: '/v1/pilot/posts/$postId',
                          body: {'action': 'publish', 'confirmation': _post.text},
                        ),
                      );
                    },
                    child: const Text('Publish'),
                  ),
                  const SizedBox(height: 16),
                  Text('Sub-agents', style: text.titleMedium),
                  Text(
                    'Research, writer, designer, social, job-hunter, and caller can work at the same time. They cannot post, apply, call, or buy.',
                    style: text.bodyMedium,
                  ),
                  OutlinedButton(
                    key: const Key('pilot-tasks'),
                    onPressed: () async {
                      try {
                        await widget.api.pilotAct(
                          widget.session,
                          method: 'POST',
                          path: '/v1/pilot/tasks',
                          body: {'role': 'research', 'action': 'research', 'title': 'Look up the company'},
                        );
                        final ran = await widget.api.pilotAct(widget.session, method: 'POST', path: '/v1/pilot/tasks/run');
                        if (mounted) {
                          setState(() {
                            _status = ran['tasks']?.toString() ?? 'Tasks finished. Nothing was posted, sent, called, or bought.';
                            _error = null;
                          });
                        }
                      } on ApiException catch (error) {
                        if (mounted) {
                          setState(() => _error = error.message);
                        }
                      }
                    },
                    child: const Text('Run the task board'),
                  ),
                  const SizedBox(height: 16),
                  Text('Calls', style: text.titleMedium),
                  Text(
                    'The assistant says it is an AI calling on your behalf. Recording stays off until you type RECORD and the other person agrees. A promise or a purchase waits for you live.',
                    style: text.bodyMedium,
                  ),
                  TextField(
                    key: const Key('pilot-number'),
                    controller: _number,
                    decoration: const InputDecoration(labelText: 'Number', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    key: const Key('pilot-goal'),
                    controller: _goal,
                    decoration: const InputDecoration(labelText: 'Goal', border: OutlineInputBorder()),
                  ),
                  SwitchListTile(
                    key: const Key('pilot-recording'),
                    contentPadding: EdgeInsets.zero,
                    title: const Text('Allow call recording'),
                    subtitle: const Text('Off. UAE practice and the other person’s local law both apply. The other person still has to agree.'),
                    value: _recording,
                    onChanged: (value) async {
                      try {
                        final result = await widget.api.pilotAct(
                          widget.session,
                          method: 'POST',
                          path: '/v1/pilot/recording',
                          body: {'enabled': value, 'confirmation': _recordWord.text},
                        );
                        if (mounted) {
                          setState(() => _recording = result['recording_opt_in'] == true);
                        }
                      } on ApiException catch (error) {
                        if (mounted) {
                          setState(() {
                            _recording = false;
                            _error = error.message;
                          });
                        }
                      }
                    },
                  ),
                  TextField(
                    key: const Key('pilot-record-confirm'),
                    controller: _recordWord,
                    decoration: const InputDecoration(labelText: 'Type RECORD to allow recording', border: OutlineInputBorder()),
                  ),
                  TextField(
                    key: const Key('pilot-call-confirm'),
                    controller: _call,
                    decoration: const InputDecoration(labelText: 'Type CALL to place this call', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 8),
                  FilledButton(
                    key: const Key('pilot-call'),
                    onPressed: () async {
                      try {
                        final draft = await widget.api.pilotAct(
                          widget.session,
                          method: 'POST',
                          path: '/v1/pilot/calls',
                          body: {'number': _number.text, 'goal': _goal.text},
                        );
                        final placed = await widget.api.pilotAct(
                          widget.session,
                          method: 'POST',
                          path: '/v1/pilot/calls/${draft['id']}/place',
                          body: {'confirmation': _call.text, 'callee_consent': false},
                        );
                        if (mounted) {
                          setState(() {
                            _status = placed['body']?.toString() ?? placed['status']?.toString();
                            _error = null;
                          });
                        }
                      } on ApiException catch (error) {
                        if (mounted) {
                          setState(() => _error = error.message);
                        }
                      }
                    },
                    child: const Text('Place call'),
                  ),
                  const SizedBox(height: 16),
                  Text('Orders', style: text.titleMedium),
                  Text('Spending limit: $_spend', key: const Key('pilot-limit'), style: text.bodyLarge),
                  Text('The limit starts at 0. A prepared order shows the total and is not bought until you type BUY.', style: text.bodyMedium),
                  TextField(
                    key: const Key('pilot-limit-input'),
                    controller: _limit,
                    keyboardType: TextInputType.number,
                    decoration: const InputDecoration(labelText: 'Spending limit in cents', border: OutlineInputBorder()),
                  ),
                  OutlinedButton(
                    key: const Key('pilot-set-limit'),
                    onPressed: () async {
                      final cents = int.tryParse(_limit.text.trim()) ?? -1;
                      try {
                        final result = await widget.api.pilotAct(
                          widget.session,
                          method: 'POST',
                          path: '/v1/pilot/limit',
                          body: {'cents': cents},
                        );
                        if (mounted) {
                          setState(() {
                            _spend = (result['spend_limit_cents'] as num?)?.toInt() ?? _spend;
                            _error = null;
                          });
                        }
                      } on ApiException catch (error) {
                        if (mounted) {
                          setState(() => _error = error.message);
                        }
                      }
                    },
                    child: const Text('Set spending limit'),
                  ),
                  TextField(
                    key: const Key('pilot-buy-confirm'),
                    controller: _buy,
                    decoration: const InputDecoration(labelText: 'Type BUY to place this order', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 8),
                  FilledButton(
                    key: const Key('pilot-buy'),
                    onPressed: () => _run(widget.api.pilotBuy(widget.session, confirmation: _buy.text)),
                    child: const Text('Buy'),
                  ),
                  if (_error != null) Text(_error!, key: const Key('pilot-error'), style: text.bodyLarge?.copyWith(color: Theme.of(context).colorScheme.error)),
                  if (_status != null) Text(_status!, key: const Key('pilot-status'), style: text.bodyLarge),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
