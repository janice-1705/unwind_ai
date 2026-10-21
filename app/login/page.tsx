// app/login/page.tsx
'use client';

import Link from 'next/link';

export default function LoginPage() {
  return (
    // Dark navy backdrop
    <div className="min-h-screen w-full bg-[#102231] flex items-center justify-center p-6 font-sans">
      
      {/* Central Beige Card */}
      <div className="w-full max-w-2xl bg-[#F4EAE0] rounded-[36px] p-16 flex flex-col items-center text-center shadow-2xl">
        
        {/* Full Unwind AI Logo Banner - Scaled to match the button width */}
        <div className="flex items-center justify-center mb-10 w-full px-4">
          <img 
            src="/logo.png" 
            alt="Unwind AI" 
            className="w-full max-w-md h-auto object-contain"
          />
        </div>

        {/* Buttons Stack */}
        <div className="w-full max-w-md space-y-5">
          <button 
            type="button"
            onClick={() => alert("Sign Up will be wired in Step 6!")}
            className="w-full py-4 bg-[#7BB899] hover:bg-[#6BA888] text-[#102231] font-semibold rounded-full transition-colors shadow-sm text-lg"
          >
            Sign Up
          </button>

          <Link href="/workspace" className="block w-full">
            <button 
              type="button"
              className="w-full py-4 bg-white hover:bg-slate-50 text-[#102231] font-semibold rounded-full transition-colors shadow-sm border border-slate-100 text-lg"
            >
              Login
            </button>
          </Link>
        </div>

      </div>
    </div>
  );
}