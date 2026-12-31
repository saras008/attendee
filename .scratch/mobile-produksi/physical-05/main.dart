import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:permission_handler/permission_handler.dart';

import 'features/attendance/data/checkout_reminders.dart';
import 'features/biometric/data/camera_evidence_source.dart';
import 'features/biometric/data/location_evidence_source.dart';
import 'features/biometric/domain/failures/capture_failure.dart';

void main() =>
    runApp(const MaterialApp(home: Probe(), debugShowCheckedModeBanner: false));

class Probe extends StatefulWidget {
  const Probe({super.key});
  @override
  State<Probe> createState() => _State();
}

class _State extends State<Probe> {
  final alarms = CheckoutReminders()..bind('synthetic', 'test');
  static const log = MethodChannel('physical05');
  String info = 'Pilih pengujian. Tidak ada pengiriman ke server.';
  bool busy = false;
  Future<void> run(Future<String> Function() action) async {
    if (busy) return;
    setState(() {
      busy = true;
      info = 'Pengujian berlangsung…';
    });
    String result;
    try {
      result = await action();
    } on CaptureFailure catch (e) {
      result = e.reason.name;
    } catch (e) {
      result = 'Gagal • ${e.runtimeType}';
    }
    await log.invokeMethod<void>('record', result);
    if (mounted) {
      setState(() {
        info = result;
        busy = false;
      });
    }
  }

  Future<String> gps() async {
    if (!(await Permission.locationWhenInUse.request()).isGranted) {
      return 'GPS • izin ditolak';
    }
    final clock = Stopwatch()..start();
    final fix = await const LocationEvidenceSourceImpl().currentLocation();
    return 'GPS • ±${fix.accuracyMeters.ceil()} m • ${clock.elapsedMilliseconds} ms • simulasi ${fix.isMocked}';
  }

  Future<String> camera() async {
    final source = CameraEvidenceSourceImpl();
    try {
      await source.initialize();
      for (int i = 0; i < 3; i++) {
        final frame = await source.captureFrame();
        if (!frame.isValidDimensions) return 'Dimensi tidak sesuai';
      }
      return 'Kamera • 3 foto valid, tidak diarsipkan';
    } finally {
      await source.dispose();
    }
  }

  Future<String> schedule(DateTime? end) async {
    final mode = await CheckoutReminders.channel.invokeMethod<String>('status');
    if (end != null && mode == 'disabled') return 'Aktifkan notifikasi dahulu';
    await alarms.update(end);
    return end == null
        ? 'Simulasi pulang • pembatalan diminta'
        : 'Akhir shift • $end • $mode';
  }

  Widget button(String label, Future<String> Function() action) =>
      OutlinedButton(
        onPressed: busy ? null : () => run(action),
        child: Text(label),
      );
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Uji lapangan 05')),
    body: ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text(info),
        const SizedBox(height: 12),
        button('Periksa GPS', gps),
        const Text(
          'Arahkan kamera depan ke objek tanpa wajah atau data pribadi.',
        ),
        button('Ambil 3 foto uji', camera),
        button('Izin notifikasi', () async {
          await Permission.notification.request();
          return await CheckoutReminders.channel.invokeMethod<String>(
                'status',
              ) ??
              'Tidak tersedia';
        }),
        button('Pengaturan alarm presisi', () async {
          await CheckoutReminders.channel.invokeMethod<void>('precision');
          return 'Periksa izin Android';
        }),
        const Text(
          'Pilih satu slot simulasi. Pemicu berikutnya dalam 90 detik.',
        ),
        for (final offset in [-15, 15, 60])
          button(
            'Slot ${offset > 0 ? "+" : ""}$offset menit',
            () => schedule(
              DateTime.now().add(Duration(seconds: 90, minutes: -offset)),
            ),
          ),
        button(
          'Uji reboot • alarm pertama 7 menit lagi',
          () => schedule(DateTime.now().add(const Duration(minutes: 22))),
        ),
        button('Shift malam • berakhir besok 00.30', () {
          final t = DateTime.now();
          return schedule(DateTime(t.year, t.month, t.day + 1, 0, 30));
        }),
        button('Simulasi pulang dan batalkan', () => schedule(null)),
      ],
    ),
  );
}
