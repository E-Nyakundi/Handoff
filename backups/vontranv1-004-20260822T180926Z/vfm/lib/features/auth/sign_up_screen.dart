import 'package:firebase_auth/firebase_auth.dart';
import 'package:flutter/material.dart';

/// Real Firebase self-registration, mirroring vontran-web-claude's
/// src/app/register/page.tsx and SignInScreen's own structure/dev-bypass
/// awareness. Closes the Phase 6 gap flagged explicitly: SignInScreen
/// existed with no way for a brand-new user (no account created via the
/// Firebase console, e.g. on the new `vontran-b5640` project) to reach it.
class SignUpScreen extends StatefulWidget {
  const SignUpScreen({super.key, required this.onSignedUp, required this.onBackToSignIn});

  final VoidCallback onSignedUp;
  final VoidCallback onBackToSignIn;

  @override
  State<SignUpScreen> createState() => _SignUpScreenState();
}

class _SignUpScreenState extends State<SignUpScreen> {
  final _emailController = TextEditingController();
  final _passwordController = TextEditingController();
  final _confirmController = TextEditingController();
  String? _error;
  bool _submitting = false;

  Future<void> _submit() async {
    if (_passwordController.text != _confirmController.text) {
      setState(() => _error = 'Passwords don\'t match.');
      return;
    }
    if (_passwordController.text.length < 6) {
      // Firebase's own minimum — surfacing it here avoids a round trip
      // to auth/weak-password just to say the same thing.
      setState(() => _error = 'Password must be at least 6 characters.');
      return;
    }
    setState(() {
      _error = null;
      _submitting = true;
    });
    try {
      await FirebaseAuth.instance.createUserWithEmailAndPassword(
        email: _emailController.text.trim(),
        password: _passwordController.text,
      );
      widget.onSignedUp();
    } on FirebaseAuthException catch (e) {
      // Real error code surfaced (not swallowed into a generic message) —
      // same lesson learned building web's /register: a masked "Sign-up
      // failed" hid auth/configuration-not-found for an hour of guessing.
      setState(() => _error = _messageFor(e.code));
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  String _messageFor(String code) {
    switch (code) {
      case 'email-already-in-use':
        return 'An account already exists for that email.';
      case 'invalid-email':
        return 'That email address looks invalid.';
      case 'weak-password':
        return 'That password is too weak — try a longer one.';
      case 'operation-not-allowed':
        return 'Email/password sign-up isn\'t enabled for this project yet.';
      case 'configuration-not-found':
        return 'Firebase Authentication hasn\'t been activated for this project yet.';
      default:
        return 'Sign-up failed ($code) — please try again.';
    }
  }

  @override
  void dispose() {
    _emailController.dispose();
    _passwordController.dispose();
    _confirmController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 360),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text('Create your Vontran account', style: Theme.of(context).textTheme.headlineSmall),
                const SizedBox(height: 24),
                TextField(
                  controller: _emailController,
                  keyboardType: TextInputType.emailAddress,
                  decoration: const InputDecoration(labelText: 'Email'),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _passwordController,
                  obscureText: true,
                  decoration: const InputDecoration(labelText: 'Password'),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _confirmController,
                  obscureText: true,
                  decoration: const InputDecoration(labelText: 'Confirm password'),
                ),
                if (_error != null) ...[
                  const SizedBox(height: 12),
                  Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
                ],
                const SizedBox(height: 20),
                FilledButton(
                  onPressed: _submitting ? null : _submit,
                  child: Text(_submitting ? 'Creating account…' : 'Create account'),
                ),
                const SizedBox(height: 12),
                TextButton(
                  onPressed: _submitting ? null : widget.onBackToSignIn,
                  child: const Text('Already have an account? Sign in'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
