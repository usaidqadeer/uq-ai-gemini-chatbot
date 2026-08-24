import { useEffect, useState } from "react";
import {
  createUserWithEmailAndPassword,
  sendEmailVerification,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signInWithPopup,
  updateProfile,
} from "firebase/auth";
import {
  FiArrowRight,
  FiCheckCircle,
  FiCpu,
  FiEye,
  FiEyeOff,
  FiLock,
  FiMail,
  FiUser,
} from "react-icons/fi";
import { auth, googleProvider } from "./firebase";
import "./Auth.css";

function friendlyError(error) {
  const code = error?.code || "";

  const messages = {
    "auth/invalid-credential": "Email ya password sahi nahi hai.",
    "auth/email-already-in-use": "Is email ka account pehle se mojood hai.",
    "auth/invalid-email": "Valid email address likhein.",
    "auth/weak-password": "Password kam az kam 6 characters ka ho.",
    "auth/popup-closed-by-user": "Google sign-in window band kar di gayi.",
    "auth/popup-blocked": "Browser ne Google popup block kar diya.",
    "auth/too-many-requests": "Bohat zyada attempts. Thori dair baad try karein.",
    "auth/network-request-failed": "Internet connection check karein.",
  };

  return messages[code] || error?.message || "Kuch ghalat ho gaya. Dobara try karein.";
}

export default function Auth() {
  const [mode, setMode] = useState("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState(() => localStorage.getItem("uq_saved_email") || "");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [rememberEmail, setRememberEmail] = useState(Boolean(localStorage.getItem("uq_saved_email")));
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  useEffect(() => {
    setError("");
    setSuccess("");
    setPassword("");
    setConfirmPassword("");
  }, [mode]);

  const saveRememberedEmail = () => {
    if (rememberEmail) localStorage.setItem("uq_saved_email", email.trim());
    else localStorage.removeItem("uq_saved_email");
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError("");
    setSuccess("");

    if (mode === "register" && password !== confirmPassword) {
      setError("Dono passwords match nahi karte.");
      return;
    }

    setLoading(true);

    try {
      if (mode === "register") {
        const credential = await createUserWithEmailAndPassword(auth, email.trim(), password);

        if (name.trim()) {
          await updateProfile(credential.user, { displayName: name.trim() });
        }

        await sendEmailVerification(credential.user);
        setSuccess("Account ban gaya. Verification email bhej di gayi hai.");
      } else {
        await signInWithEmailAndPassword(auth, email.trim(), password);
        saveRememberedEmail();
      }
    } catch (authError) {
      setError(friendlyError(authError));
    } finally {
      setLoading(false);
    }
  };

  const handleGoogleLogin = async () => {
    setError("");
    setSuccess("");
    setLoading(true);

    try {
      await signInWithPopup(auth, googleProvider);
    } catch (authError) {
      setError(friendlyError(authError));
    } finally {
      setLoading(false);
    }
  };

  const handleForgotPassword = async () => {
    setError("");
    setSuccess("");

    if (!email.trim()) {
      setError("Password reset ke liye pehle email likhein.");
      return;
    }

    setLoading(true);

    try {
      await sendPasswordResetEmail(auth, email.trim());
      setSuccess("Password reset link aap ki email par bhej diya gaya hai.");
    } catch (authError) {
      setError(friendlyError(authError));
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="auth-page">
      <div className="auth-glow auth-glow-one" />
      <div className="auth-glow auth-glow-two" />

      <section className="auth-card">
        <div className="auth-brand">
          <div className="auth-logo"><FiCpu /></div>
          <div>
            <h1>UQ <span>AI</span></h1>
            <p>Intelligent local assistant</p>
          </div>
        </div>

        <div className="auth-heading">
          <span className="auth-kicker">SECURE AI WORKSPACE</span>
          <h2>{mode === "login" ? "Welcome back" : "Create your account"}</h2>
          <p>
            {mode === "login"
              ? "Sign in to continue your conversations."
              : "Join UQ AI and start a private workspace."}
          </p>
        </div>

        <form onSubmit={handleSubmit}>
          {mode === "register" && (
            <label className="auth-field">
              <span>Full name</span>
              <div><FiUser /><input value={name} onChange={(e) => setName(e.target.value)} placeholder="Muhammad Usaid" required /></div>
            </label>
          )}

          <label className="auth-field">
            <span>Email</span>
            <div><FiMail /><input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" autoComplete="email" required /></div>
          </label>

          <label className="auth-field">
            <span>Password</span>
            <div>
              <FiLock />
              <input
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimum 6 characters"
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                minLength="6"
                required
              />
              <button type="button" className="password-toggle" onClick={() => setShowPassword((value) => !value)} aria-label="Show or hide password">
                {showPassword ? <FiEyeOff /> : <FiEye />}
              </button>
            </div>
          </label>

          {mode === "register" && (
            <label className="auth-field">
              <span>Confirm password</span>
              <div><FiLock /><input type={showPassword ? "text" : "password"} value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} placeholder="Password dobara likhein" minLength="6" required /></div>
            </label>
          )}

          {mode === "login" && (
            <div className="auth-options">
              <label className="remember-option">
                <input type="checkbox" checked={rememberEmail} onChange={(e) => setRememberEmail(e.target.checked)} />
                <span>Remember my email</span>
              </label>
              <button type="button" onClick={handleForgotPassword}>Forgot password?</button>
            </div>
          )}

          {error && <div className="auth-message error">{error}</div>}
          {success && <div className="auth-message success"><FiCheckCircle />{success}</div>}

          <button className="primary-auth-button" type="submit" disabled={loading}>
            {loading ? "Please wait..." : mode === "login" ? "Sign in" : "Create account"}
            {!loading && <FiArrowRight />}
          </button>
        </form>

        <div className="auth-divider"><span>or continue with</span></div>

        <button className="google-button" type="button" onClick={handleGoogleLogin} disabled={loading}>
          <span className="google-g">G</span>
          Continue with Google
        </button>

        <p className="auth-switch">
          {mode === "login" ? "Don't have an account?" : "Already have an account?"}
          <button type="button" onClick={() => setMode(mode === "login" ? "register" : "login")}>
            {mode === "login" ? "Create one" : "Sign in"}
          </button>
        </p>
      </section>
    </main>
  );
}