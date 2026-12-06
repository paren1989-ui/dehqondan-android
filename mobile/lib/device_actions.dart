import 'package:flutter/services.dart';

const botName = 'DehqondanXaridorgacha_bot';
const botUrl = 'https://t.me/$botName';
const deviceActions = MethodChannel('uz.dehqondan.market/device');

Future<void> openTelegram({required bool preferApp}) async {
  if (preferApp && await deviceActions.invokeMethod<bool>('telegram') == true)
    return;
  if (await deviceActions.invokeMethod<bool>('web', botUrl) != true) {
    throw PlatformException(code: 'no_browser');
  }
}

Future<void> openReceipt(Uint8List bytes) =>
    deviceActions.invokeMethod<void>('pdf', bytes);
