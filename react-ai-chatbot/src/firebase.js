import { initializeApp } from "firebase/app";
import {
  getAuth,
  GoogleAuthProvider,
  setPersistence,
  browserLocalPersistence,
} from "firebase/auth";

const firebaseConfig = {
  apiKey: "AIzaSyC6OsmoB19w1PNgjHmt_gT46QkeHKLDCqs",
  authDomain: "uq-ai-chatbot.firebaseapp.com",
  projectId: "uq-ai-chatbot",
  storageBucket: "uq-ai-chatbot.firebasestorage.app",
  messagingSenderId: "200343147650",
  appId: "1:200343147650:web:1a8d44053d71c0b64d909b",
};

const app = initializeApp(firebaseConfig);

export const auth = getAuth(app);
export const googleProvider = new GoogleAuthProvider();

googleProvider.setCustomParameters({
  prompt: "select_account",
});

setPersistence(auth, browserLocalPersistence).catch((error) => {
  console.error("Firebase persistence error:", error);
});

export default app;