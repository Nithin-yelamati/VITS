import { initializeApp } from "firebase/app";
import { getAuth, GoogleAuthProvider } from "firebase/auth";

const firebaseConfig = {
  apiKey: "AIzaSyBddbAnEDwaNzwotQteMCDnfY3xMXZVYJo",
  authDomain: "vits-cb204.firebaseapp.com",
  projectId: "vits-cb204",
  storageBucket: "vits-cb204.firebasestorage.app",
  messagingSenderId: "141921832678",
  appId: "1:141921832678:web:31d7e0c056e381842cb527",
  measurementId: "G-Q34XL1H5S8"
};

const app = initializeApp(firebaseConfig);
const auth = getAuth(app);
const googleProvider = new GoogleAuthProvider();

export { auth, googleProvider };
