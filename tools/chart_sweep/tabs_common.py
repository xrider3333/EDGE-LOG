"""What tabs.py and saves.py share: the live addresses that are refused, and the sign-in of the test page."""
HOSTS=('firestore.googleapis','identitytoolkit','securetoken','firebaseinstallations','google-analytics','googletagmanager',':8791')
SIGN="""u=>{currentUser={uid:u,email:'sweep@local',displayName:'sweep',getIdToken:()=>Promise.reject(new Error('sweep: no token')),isAnonymous:false};try{Object.defineProperty(auth,'currentUser',{get:()=>currentUser,configurable:true});}catch(e){}window._elLocalP=null;subscribeAll(u);}"""
