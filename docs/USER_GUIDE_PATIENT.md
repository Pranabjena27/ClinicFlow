# ClinicFlow — Patient User Guide

**Audience:** Patients & Family Caregivers  
**View URL:** `?view=patient` (`Patient Portal` navigation tab)  
**Supported Languages:** English (`EN`), Hindi (`हिन्दी`), Odia (`ଓଡ଼ିଆ`)  
**Last Updated:** 2026-12-03

---

## 1. What You Can Do in the Patient Portal

- Browse clinic specialists, consultation fees, cabin numbers, and consulting days.
- View real-time available time slots for today and upcoming dates.
- Create your Patient Account (or sign in) to receive your unique clinic **UHID**.
- Book, reschedule, or cancel appointments online.
- Track your live queue token number and estimated wait time from your mobile phone.
- Receive turn reminders via in-app notification alerts (and clinic-enabled channels).

---

## 2. Selecting Your Language

At the top of the screen, tap:
- **`EN`** for English
- **`हिन्दी`** for Hindi
- **`ଓଡ଼ିଆ`** for Odia

All dates, appointment times, token labels, and waiting messages display in **Indian Standard Time (`Asia/Kolkata` / IST)**.

---

## 3. Creating Your Patient Account / Signing In

1. Open the **`Patient Portal`** tab (`?view=patient`).
2. Tap the **Sign In / Register** panel:
   - **New Patient:** Click **`Create Patient Account`**, enter your **Full Name**, **10-digit Mobile Number**, **Age**, **Gender**, optional **Email**, **Password**, and accept the treatment/privacy consent notice. Your **UHID** is generated automatically.
   - **Returning Patient:** Sign in using your registered **Phone Number** (or Email) and **Password**.
3. Your session uses a secure cookie (`HttpOnly`). Always tap **`Sign Out`** if using a shared kiosk or family computer.

---

## 4. Booking an Appointment (`Specialist Directory` Tab)

1. Filter doctors using **`All Specialties`** or type a doctor name/specialty in the search box.
2. Notice availability badges: doctors currently **`On Leave`** display an availability warning and cannot be booked on leave dates.
3. On your chosen doctor's card, tap **`View Available Slots`**.
4. Choose a date (**`Today`**, **`Tomorrow`**, or another date within the booking window).
5. Pick an open slot under **Morning Shift** or **Evening Shift**.
6. Review the **Appointment Reservation Summary**, enter your **Chief Medical Concern / Visit Reason** (e.g., `"Routine blood pressure check"`), and tap **`Confirm Appointment & Reserve Token`**.

> [!NOTE]
> **Important Check-In Rule:** Booking online **pre-reserves** your consultation slot and provisional token. When you arrive at the clinic, report to Reception (or use eligible self check-in if enabled by your clinic) so your token enters the active **`WAITING`** queue shown on the Waiting Room TV.

---

## 5. Tracking Your Queue & Managing Appointments (`My Appointments & Tokens` Tab)

1. Tap **`My Appointments & Tokens`**.
2. For upcoming appointments, you can:
   - **`Reschedule`:** Pick another available slot and enter a brief reason.
   - **`Cancel Appointment`:** Free your slot if you cannot visit, providing a cancellation reason.
   - **Check In** (when arrived within allowed window, if enabled for the visit) or check in at the clinic front desk.
3. **Live Queue Tracker:** Once checked in, watch your live **Token Status** (`WAITING` → `CALLED` → `IN_CONSULTATION` → `COMPLETED`), current serving token, tokens ahead of you, and cabin label in real time via WebSocket auto-updates.

---

## 6. Mobile & PWA Installation Tip

On Android Chrome or iOS Safari:
- Open ClinicFlow (`?view=patient`) and tap **Install App** (or Chrome menu → **Add to Home screen**) to launch ClinicFlow quickly from your phone home screen.
- **Privacy Guarantee:** Your personal medical prescriptions and doctor clinical notes are **never** cached offline on your phone's local storage. An active internet/clinic connection is required to view clinical details.

---

## Related Documentation
- [Waiting Room TV Setup Guide](WAITING_ROOM_TV_SETUP.md)
- [Troubleshooting Guide](TROUBLESHOOTING.md)
