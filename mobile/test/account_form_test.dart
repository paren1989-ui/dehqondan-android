import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:dehqondan_xaridorgacha/account_form.dart';
import 'package:dehqondan_xaridorgacha/api.dart';
import 'package:dehqondan_xaridorgacha/device_actions.dart';

class LocalApi extends Api {
  LocalApi() : super('https://test.example');
  final requests = <String>[];
  @override
  Future<dynamic> request(String method, String path,
      {Object? json, Uint8List? file}) async {
    requests.add(path);
    return path == '/auth/begin'
        ? {'session': 'opaque-app-session', 'start': 'x' * 32}
        : {'token': 'verified-token'};
  }
}

void main() {
  testWidgets('Ariza Telegramdan qaytganda va ekran qayta ochilganda tiklanadi',
      (t) async {
    FlutterSecureStorage.setMockInitialValues({});
    final api = LocalApi();
    String? accepted;
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    final calls = <MethodCall>[];
    messenger.setMockMethodCallHandler(deviceActions, (m) async {
      calls.add(m);
      return true;
    });
    addTearDown(() => messenger.setMockMethodCallHandler(deviceActions, null));
    Widget screen() => MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
                child: AccountForm(
                    api: api,
                    onLogin: (token, _) async {
                      accepted = token;
                    }))));
    await t.pumpWidget(screen());
    await t.pumpAndSettle();
    await t.tap(find.text('Ro‘yxatdan o‘tish'));
    await t.pumpAndSettle();
    final fields = find.byType(TextFormField);
    for (final pair in [
      'Ali Valiyev',
      '+998901234567',
      'Surxondaryo',
      'Termiz',
      'Parol-123',
      'Parol-123'
    ].asMap().entries) {
      await t.ensureVisible(fields.at(pair.key));
      await t.enterText(fields.at(pair.key), pair.value);
    }
    await t.ensureVisible(find.text('Telegram orqali kod olish'));
    await t.tap(find.text('Telegram orqali kod olish'));
    await t.pumpAndSettle();
    expect(calls.single.method, 'registration');
    expect(calls.single.arguments, 'x' * 32);
    const vault = FlutterSecureStorage();
    final raw = await vault.read(key: 'auth.pending.${api.base}');
    expect(raw, isNot(contains('Parol-123')));
    expect(jsonDecode(raw!)['district'], 'Termiz');
    await t.pumpWidget(const SizedBox());
    await t.pumpWidget(screen());
    await t.pumpAndSettle();
    expect(find.text('Telegramdagi kodni kiriting'), findsOneWidget);
    await t.enterText(find.byType(TextFormField), '654321');
    await t.ensureVisible(find.text('Tasdiqlash'));
    await t.tap(find.text('Tasdiqlash'));
    await t.pumpAndSettle();
    expect(accepted, 'verified-token');
    expect(api.requests, ['/auth/begin', '/auth/confirm']);
  });
  testWidgets('Parollar mos kelmasa so‘rov yuborilmaydi', (t) async {
    FlutterSecureStorage.setMockInitialValues({});
    final api = LocalApi();
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
                child: AccountForm(api: api, onLogin: (_, __) async {})))));
    await t.pumpAndSettle();
    await t.tap(find.text('Parolni unutdingizmi?'));
    await t.pumpAndSettle();
    final fields = find.byType(TextFormField);
    await t.enterText(fields.at(0), '+998901234567');
    await t.enterText(fields.at(1), 'password-1');
    await t.enterText(fields.at(2), 'password-2');
    await t.ensureVisible(find.text('Telegram orqali kod olish'));
    await t.tap(find.text('Telegram orqali kod olish'));
    await t.pumpAndSettle();
    expect(find.text('Parollar bir xil emas.'), findsOneWidget);
    expect(api.requests, isEmpty);
  });
}
