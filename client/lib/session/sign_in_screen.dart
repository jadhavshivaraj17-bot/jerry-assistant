import 'package:flutter/material.dart';

import '../api/jerry_api.dart';

class SignInScreen extends StatefulWidget {
  const SignInScreen({super.key, required this.api, required this.onSignedIn, required this.onBack});

  final JerryApi api;
  final ValueChanged<AccountSession> onSignedIn;
  final VoidCallback onBack;

  @override
  State<SignInScreen> createState() => _SignInScreenState();
}

class _SignInScreenState extends State<SignInScreen> {
  final _email = TextEditingController();
  final _password = TextEditingController();
  final _device = TextEditingController(text: 'Phone');
  var _create = true;
  var _busy = false;
  String? _error;

  @override
  void dispose() {
    _email.dispose();
    _password.dispose();
    _device.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: const Text('JERRY')),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
              children: [
                Text(_create ? 'Create your account' : 'Sign in', style: text.headlineSmall),
                const SizedBox(height: 8),
                Text(
                  'The assistant stays with this account. A second device pairs with a code from one you already trust.',
                  style: text.bodyLarge,
                ),
                const SizedBox(height: 16),
                TextField(
                  key: const Key('account-email'),
                  controller: _email,
                  keyboardType: TextInputType.emailAddress,
                  autofillHints: const [AutofillHints.email],
                  decoration: const InputDecoration(labelText: 'Email', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 12),
                TextField(
                  key: const Key('account-password'),
                  controller: _password,
                  obscureText: true,
                  decoration: const InputDecoration(
                    labelText: 'Password',
                    helperText: 'At least 8 characters.',
                    border: OutlineInputBorder(),
                  ),
                ),
                if (_create) ...[
                  const SizedBox(height: 12),
                  TextField(
                    key: const Key('account-device'),
                    controller: _device,
                    decoration: const InputDecoration(labelText: 'Name this device', border: OutlineInputBorder()),
                  ),
                ],
                if (_error != null) ...[
                  const SizedBox(height: 12),
                  Text(_error!, style: text.bodyLarge?.copyWith(color: Theme.of(context).colorScheme.error)),
                ],
                const SizedBox(height: 16),
                FilledButton(
                  onPressed: _busy ? null : _submit,
                  child: Text(_busy ? 'Working' : (_create ? 'Create account' : 'Sign in')),
                ),
                const SizedBox(height: 8),
                TextButton(
                  onPressed: _busy
                      ? null
                      : () => setState(() {
                            _create = !_create;
                            _error = null;
                          }),
                  child: Text(_create ? 'I already have an account' : 'Create an account'),
                ),
                TextButton(onPressed: _busy ? null : widget.onBack, child: const Text('Back')),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _submit() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final session = _create
          ? await widget.api.register(
              email: _email.text.trim(),
              password: _password.text,
              deviceName: _device.text.trim(),
              platform: 'android',
            )
          : await widget.api.signIn(email: _email.text.trim(), password: _password.text);
      if (!mounted) {
        return;
      }
      widget.onSignedIn(session);
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    } finally {
      if (mounted) {
        setState(() => _busy = false);
      }
    }
  }
}
