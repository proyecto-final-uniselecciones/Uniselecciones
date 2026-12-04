import 'package:go_router/go_router.dart';

import '../features/auth/presentation/login_screen.dart';
import '../features/auth/presentation/change_password_screen.dart';
import '../features/home/presentation/home_screen.dart';
import '../features/home/presentation/institution_management_screen.dart';
import '../features/home/presentation/coach_management_screen.dart';
import '../features/matches/presentation/match_calendar_screen.dart';

final GoRouter appRouter = GoRouter(
  // Home decide si muestra el panel restaurado o redirige a acceso.
  initialLocation: '/home',
  routes: [
    GoRoute(
      path: '/login',
      name: 'login',
      builder: (context, state) => const LoginScreen(),
    ),
    GoRoute(
      path: '/home',
      name: 'home',
      builder: (context, state) => const HomeScreen(),
    ),
    GoRoute(
      path: '/change-password',
      name: 'change-password',
      builder: (context, state) => const ChangePasswordScreen(),
    ),
    GoRoute(
      path: '/institution-management',
      name: 'institution-management',
      builder: (context, state) => const InstitutionManagementScreen(),
    ),
    GoRoute(
      path: '/coach-management',
      name: 'coach-management',
      builder: (context, state) => const CoachManagementScreen(),
    ),
    GoRoute(
      path: '/calendar',
      name: 'calendar',
      builder: (context, state) => const MatchCalendarScreen(),
    ),
    GoRoute(
      path: '/calendar/:matchId',
      name: 'match-detail',
      builder: (context, state) => MatchDetailScreen(
        matchId: int.tryParse(state.pathParameters['matchId'] ?? '') ?? 0,
      ),
    ),
  ],
);
