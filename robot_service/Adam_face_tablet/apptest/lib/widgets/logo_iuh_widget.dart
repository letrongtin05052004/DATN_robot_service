import 'package:flutter/material.dart';

/// Widget Logo IUH chính thức với KÍCH THƯỚC & VỊ TRÍ THỐNG NHẤT CỐ ĐỊNH.
/// Được đặt cố định ở góc trên bên trái màn hình tablet (Positioned top: 40, left: 40).
class LogoIuhWidget extends StatelessWidget {
  final double top;
  final double left;
  final double height;

  const LogoIuhWidget({
    super.key,
    this.top = 40.0,
    this.left = 40.0,
    this.height = 65.0,
  });

  @override
  Widget build(BuildContext context) {
    return Positioned(
      top: top,
      left: left,
      child: Image.asset(
        'assets/images/logo_iuh.png',
        height: height,
        fit: BoxFit.contain,
        errorBuilder: (context, error, stackTrace) {
          // Fallback hiển thị chữ Logo IUH chuẩn nếu chưa tải được asset
          return Container(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            decoration: BoxDecoration(
              color: Colors.white.withValues(alpha: 0.1),
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: Colors.amber, width: 1.5),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: const [
                Icon(Icons.school, color: Colors.amber, size: 28),
                SizedBox(width: 8),
                Text(
                  'IUH ROBOTICS',
                  style: TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.bold,
                    fontSize: 18,
                    letterSpacing: 1.2,
                  ),
                ),
              ],
            ),
          );
        },
      ),
    );
  }
}
