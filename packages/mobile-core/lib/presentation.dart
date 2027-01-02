import 'package:material_ui/material_ui.dart';

abstract final class AppTokens {
  static const brand = Color(0xff275440);
  static const canvas = Color(0xfff6f5f0);
  static const contentWidth = 720.0;
  static const gutter = 20.0;

  static ThemeData theme() => ThemeData(
    colorScheme: ColorScheme.fromSeed(seedColor: brand),
    scaffoldBackgroundColor: canvas,
    useMaterial3: true,
  );
}

class AccountLabels {
  const AccountLabels(this.signIn, this.refresh, this.claim, this.signOut);
  final String signIn, refresh, claim, signOut;

  static const english = AccountLabels(
    'Sign in',
    'Refresh records',
    'Claim receipt link',
    'Sign out',
  );
  static AccountLabels forLanguage(String language) => switch (language) {
    'hi' => const AccountLabels(
      'साइन इन करें',
      'रिकॉर्ड रीफ़्रेश करें',
      'रसीद लिंक जोड़ें',
      'साइन आउट करें',
    ),
    'ta' => const AccountLabels(
      'உள்நுழைக',
      'பதிவுகளைப் புதுப்பிக்கவும்',
      'ரசீது இணைப்பைச் சேர்க்கவும்',
      'வெளியேறு',
    ),
    'te' => const AccountLabels(
      'సైన్ ఇన్ చేయండి',
      'రికార్డులను నవీకరించండి',
      'రసీదు లింక్‌ను జోడించండి',
      'సైన్ అవుట్ చేయండి',
    ),
    _ => english,
  };
}
