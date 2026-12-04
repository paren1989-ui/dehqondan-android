import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:dehqondan_xaridorgacha/main.dart';
import 'package:dehqondan_xaridorgacha/api.dart';

class SellerApi extends Api {
  SellerApi() : super('https://example.org');
  @override
  Future<dynamic> request(String method, String path,
      {Object? json, Uint8List? file}) async {
    final data = json as Map;
    final pay = data['kind'] == 'section';
    return {
      'role': 'seller',
      'admin': true,
      'state': null,
      'sections': [
        {'label': 'Komissiya', 'value': 'Komissiya'},
        {'label': 'Buyurtma cheklari', 'value': '/orderpayments'}
      ],
      'cards': [
        if (pay) {'text': 'Qarz: 1 000 so‘m', 'buttons': [], 'media': null}
      ]
    };
  }
}

void main() {
  testWidgets('Kirish va server manzilini sozlash', (tester) async {
    FlutterSecureStorage.setMockInitialValues({});
    await tester.binding.setSurfaceSize(const Size(800, 1000));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    await tester.pumpWidget(const Market());
    await tester.pumpAndSettle();
    expect(find.text('Kabinetga kirish'), findsOneWidget);
    expect(find.text('Telegram botga o‘tish'), findsOneWidget);
    expect(find.text('@DehqondanXaridorgacha_bot'), findsOneWidget);
    expect(find.text('Katalogni ko‘rish'), findsOneWidget);
    await tester.tap(find.byIcon(Icons.settings_outlined));
    await tester.pumpAndSettle();
    expect(find.text('HTTPS manzil'), findsOneWidget);
  });
  testWidgets('Sotuvchi va administrator kabinetlaridan foydalanish',
      (tester) async {
    FlutterSecureStorage.setMockInitialValues({'session': 'test-session'});
    await tester.pumpWidget(MaterialApp(home: MarketHome(client: SellerApi())));
    await tester.pumpAndSettle();
    expect(find.text('Sotuvchi kabineti'), findsOneWidget);
    await tester.tap(find.text('Komissiya'));
    await tester.pumpAndSettle();
    expect(find.text('Qarz: 1 000 so‘m'), findsOneWidget);
    await tester.tap(find.text('Administrator'));
    await tester.pumpAndSettle();
    expect(find.text('Buyurtma cheklari'), findsOneWidget);
  });
  test('API manzilini tekshirish', () {
    expect(Api('https://example.org/').uri('/health').toString(),
        'https://example.org/health');
    expect(() => Api('http://example.org').uri('/health'),
        throwsA(isA<MarketError>()));
  });
}
