import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'api.dart';
import 'device_actions.dart';

enum AccountMode { login, register, reset, code }

class AccountForm extends StatefulWidget {
  final Api api;
  final Future<void> Function(String token, bool remember) onLogin;
  const AccountForm({super.key, required this.api, required this.onLogin});
  @override
  State<AccountForm> createState() => _AccountFormState();
}

class _AccountFormState extends State<AccountForm> {
  static const vault = FlutterSecureStorage();
  final key = GlobalKey<FormState>();
  final number = TextEditingController(text: '+998'),
      password = TextEditingController(),
      repeat = TextEditingController(),
      name = TextEditingController(),
      region = TextEditingController(),
      district = TextEditingController(),
      otp = TextEditingController();
  AccountMode mode = AccountMode.login;
  String role = 'buyer', message = '', session = '', start = '';
  bool keep = true, visible = false, busy = false;
  String get draftKey => 'auth.pending.${widget.api.base}';
  @override
  void initState() {
    super.initState();
    restore();
  }

  Future<void> restore() async {
    final raw = await vault.read(key: draftKey);
    if (raw == null || !mounted) return;
    final d = jsonDecode(raw);
    if (DateTime.now().millisecondsSinceEpoch >= d['expires']) {
      await vault.delete(key: draftKey);
      return;
    }
    setState(() {
      session = d['session'];
      start = d['start'];
      keep = d['keep'];
      number.text = d['phone'];
      name.text = d['name'];
      region.text = d['region'];
      district.text = d['district'];
      role = d['role'];
      mode = AccountMode.code;
    });
  }

  @override
  void dispose() {
    for (final c in [number, password, repeat, name, region, district, otp]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> launch() async {
    if (await deviceActions.invokeMethod<bool>('registration', start) != true) {
      throw MarketError('Telegram yoki brauzerni ochib bo‘lmadi.');
    }
  }

  Future<void> perform(Future<void> Function() f) async {
    if (busy) return;
    setState(() {
      busy = true;
      message = '';
    });
    try {
      await f();
    } catch (e) {
      if (mounted)
        setState(() => message = e is MarketError
            ? (e.status == 404
                ? 'Bu amal uchun serverga V2.2 yangilanishi kerak. Hozir /mobile orqali kirishingiz mumkin.'
                : e.message)
            : 'Internet yoki Telegram bilan aloqa o‘rnatilmadi. Qayta urinib ko‘ring.');
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> submit() async {
    if (!(key.currentState?.validate() ?? false)) return;
    await perform(() async {
      if (mode == AccountMode.login || mode == AccountMode.code) {
        final verify = mode == AccountMode.code;
        final result = await widget.api.request(
            'POST', verify ? '/auth/confirm' : '/auth/login',
            json: verify
                ? {'session': session, 'code': otp.text}
                : {'phone': number.text, 'password': password.text});
        await vault.delete(key: draftKey);
        await widget.onLogin(result['token'], keep);
        return;
      }
      final register = mode == AccountMode.register;
      final result = await widget.api.request('POST', '/auth/begin', json: {
        'purpose': register ? 'register' : 'reset',
        'phone': number.text,
        'password': password.text,
        'name': name.text.trim(),
        'region': region.text.trim(),
        'district': district.text.trim(),
        'role': role
      });
      session = result['session'];
      start = result['start'] ?? '';
      await vault.write(
          key: draftKey,
          value: jsonEncode({
            'session': session,
            'start': start,
            'keep': keep,
            'phone': number.text,
            'role': role,
            'name': name.text,
            'region': region.text,
            'district': district.text,
            'expires': DateTime.now()
                .add(const Duration(minutes: 15))
                .millisecondsSinceEpoch
          }));
      password.clear();
      repeat.clear();
      otp.clear();
      if (!mounted) return;
      setState(() => mode = AccountMode.code);
      if (register) await launch();
    });
  }

  void switchTo(AccountMode next) {
    setState(() {
      mode = next;
      message = '';
      password.clear();
      repeat.clear();
      otp.clear();
    });
  }

  Widget field(String label, TextEditingController c,
      {bool secret = false,
      TextInputType? type,
      String? Function(String)? validate}) {
    return Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: TextFormField(
            controller: c,
            obscureText: secret && !visible,
            keyboardType: type,
            autocorrect: !secret,
            enableSuggestions: !secret,
            decoration: InputDecoration(labelText: label),
            validator: (v) =>
                validate?.call(v ?? '') ??
                ((v ?? '').trim().isEmpty ? 'Maydonni to‘ldiring.' : null)));
  }

  @override
  Widget build(BuildContext context) {
    final register = mode == AccountMode.register,
        code = mode == AccountMode.code,
        login = mode == AccountMode.login;
    return Form(
        key: key,
        child:
            Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text(
              switch (mode) {
                AccountMode.login => 'Kabinetga kirish',
                AccountMode.register => 'Ro‘yxatdan o‘tish',
                AccountMode.reset => 'Parolni tiklash',
                AccountMode.code => 'Telegramdagi kodni kiriting'
              },
              style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: 14),
          if (!code) ...[
            if (register)
              field('Ism va familiya', name,
                  validate: (v) => v.trim().split(RegExp(r'\s+')).length < 2
                      ? 'Ism va familiyangizni kiriting.'
                      : null),
            field('Telefon raqami (+998)', number,
                type: TextInputType.phone,
                validate: (v) =>
                    RegExp(r'^\+?998[0-9]{9}$').hasMatch(v.replaceAll(' ', ''))
                        ? null
                        : 'Masalan, +998901234567'),
            if (register) ...[
              field('Viloyat', region),
              field('Tuman yoki shahar', district),
              DropdownButtonFormField<String>(
                  value: role,
                  decoration: const InputDecoration(labelText: 'Faoliyat turi'),
                  items: const [
                    DropdownMenuItem(value: 'buyer', child: Text('Xaridor')),
                    DropdownMenuItem(value: 'seller', child: Text('Sotuvchi'))
                  ],
                  onChanged: (v) => setState(() => role = v ?? 'buyer')),
              const SizedBox(height: 10)
            ],
            field(login ? 'Parol' : 'Yangi parol (kamida 8 belgi)', password,
                secret: true,
                validate: (v) =>
                    !login && v.length < 8 ? 'Kamida 8 belgi kiriting.' : null),
            if (!login)
              field('Parolni takrorlang', repeat,
                  secret: true,
                  validate: (v) =>
                      v == password.text ? null : 'Parollar bir xil emas.'),
            CheckboxListTile(
                value: visible,
                onChanged: (v) => setState(() => visible = v ?? false),
                title: const Text('Parolni ko‘rsatish')),
            CheckboxListTile(
                value: keep,
                onChanged: (v) => setState(() => keep = v ?? false),
                title: const Text('Meni eslab qolish')),
          ] else ...[
            Text(start.isEmpty
                ? 'Agar hisob bog‘langan bo‘lsa, kod Telegram’ga yuboriladi.'
                : 'Botda Start tugmasini bosing va o‘z kontaktingizni ulashing.'),
            Text(number.text),
            const SizedBox(height: 10),
            field('6 xonali kod', otp,
                type: TextInputType.number,
                validate: (v) => RegExp(r'^[0-9]{6}$').hasMatch(v)
                    ? null
                    : '6 ta raqam kiriting.'),
            if (start.isNotEmpty)
              TextButton(
                  onPressed: busy ? null : () => perform(launch),
                  child: const Text('Telegramni ochish')),
            TextButton(
                onPressed: busy
                    ? null
                    : () => perform(() async {
                          await widget.api.request('POST', '/auth/resend',
                              json: {'session': session});
                          if (mounted)
                            setState(() => message =
                                'Kodlar oralig‘i kamida 60 soniya. Telegramni tekshiring.');
                        }),
                child: const Text('Kodni qayta yuborish'))
          ],
          if (message.isNotEmpty)
            Padding(padding: const EdgeInsets.all(8), child: Text(message)),
          if (busy) const LinearProgressIndicator(),
          FilledButton(
              onPressed: busy ? null : submit,
              child: Text(login
                  ? 'Kirish'
                  : code
                      ? 'Tasdiqlash'
                      : 'Telegram orqali kod olish')),
          if (login) ...[
            OutlinedButton(
                onPressed: busy ? null : () => switchTo(AccountMode.register),
                child: const Text('Ro‘yxatdan o‘tish')),
            TextButton(
                onPressed: busy ? null : () => switchTo(AccountMode.reset),
                child: const Text('Parolni unutdingizmi?'))
          ] else
            TextButton(
                onPressed: busy
                    ? null
                    : () async {
                        await vault.delete(key: draftKey);
                        if (mounted) switchTo(AccountMode.login);
                      },
                child: const Text('Kirish oynasiga qaytish'))
        ]));
  }
}
