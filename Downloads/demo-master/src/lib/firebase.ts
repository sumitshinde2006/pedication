// Import the functions you need from the SDKs you need
import { initializeApp } from "firebase/app";
import { getAnalytics } from "firebase/analytics";
import { getAuth } from "firebase/auth";

// Your web app's Firebase configuration
// For Firebase JS SDK v7.20.0 and later, measurementId is optional
const firebaseConfig = {
  apiKey: "AIzaSyACYCeWTuGIbUs0rnX871C8He0zr_Kosxk",
  authDomain: "bike-8aae2.firebaseapp.com",
  projectId: "bike-8aae2",
  storageBucket: "bike-8aae2.firebasestorage.app",
  messagingSenderId: "84277088480",
  appId: "1:84277088480:web:0cfbed271f971fa7280085",
  measurementId: "G-RVH5K6PVJ3"
};

// Initialize Firebase
const app = initializeApp(firebaseConfig);

// Initialize Firebase Authentication and get a reference to the service
export const auth = getAuth(app);

// Initialize Analytics (only in browser environment)
let analytics;
if (typeof window !== 'undefined') {
  analytics = getAnalytics(app);
}

export { analytics };
export default app;
