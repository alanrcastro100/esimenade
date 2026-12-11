import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { ProtectedRoute } from "./components/ProtectedRoute";
import { AuthProvider, useAuth } from "./contexts/AuthContext";
import { AdminExamReviewPage } from "./pages/AdminExamReviewPage";
import { AdminHomePage } from "./pages/AdminHomePage";
import { AttemptResultPage } from "./pages/AttemptResultPage";
import { ExamAttemptPage } from "./pages/ExamAttemptPage";
import { LoginPage } from "./pages/LoginPage";
import { StudentHomePage } from "./pages/StudentHomePage";

function RootRedirect() {
  const { user, loading } = useAuth();
  if (loading) return null;
  if (!user) return <Navigate to="/login" replace />;
  return <Navigate to={user.role === "admin" ? "/admin" : "/exams"} replace />;
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<RootRedirect />} />
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/admin"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <AdminHomePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/exams/:examId/review"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <AdminExamReviewPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/exams"
            element={
              <ProtectedRoute allowedRoles={["student", "admin"]}>
                <StudentHomePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/exams/:examId/attempt/:attemptId"
            element={
              <ProtectedRoute allowedRoles={["student", "admin"]}>
                <ExamAttemptPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/attempts/:attemptId/result"
            element={
              <ProtectedRoute allowedRoles={["student", "admin"]}>
                <AttemptResultPage />
              </ProtectedRoute>
            }
          />
          <Route path="*" element={<RootRedirect />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
