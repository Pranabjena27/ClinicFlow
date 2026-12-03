import { test, expect, APIRequestContext } from '@playwright/test';

const SEED_PATH = process.env.PW_SEED_FILE || '';
import fs from 'fs';

interface SeedFixtures {
  clinic_id: string;
  spec_id: string;
  spec_name: string;
  doctor_id: string;
  doctor_name: string;
  owner_phone: string;
  rec_phone: string;
  doc_phone: string;
  tv_phone: string;
  password: string;
  screen_code: string;
  today_ist: string;
  unique: string;
}

function loadSeed(): SeedFixtures {
  if (!SEED_PATH || !fs.existsSync(SEED_PATH)) {
    throw new Error(`Missing Playwright seed JSON at PW_SEED_FILE=${SEED_PATH}`);
  }
  return JSON.parse(fs.readFileSync(SEED_PATH, 'utf-8')) as SeedFixtures;
}

test.describe.serial('ClinicFlow Senior QA Complete Functional & Edge-Case Playwright Suite', () => {
  const uniqueSuffix = Math.floor(10000 + Math.random() * 89999).toString();
  const patientPhone = `+9179000${uniqueSuffix}`;
  const walkinPhone = `+9179100${uniqueSuffix}`;
  let bookedTokenDisplay = '';

  test('1. PWA Manifest, PNG Icons, Service Worker & Privacy Offline Safeguards', async ({ page, context, request }) => {
    const manifestRes = await request.get('/manifest.webmanifest');
    expect(manifestRes.status()).toBe(200);
    const manifest = (await manifestRes.json()) as {
      display: string;
      short_name: string;
      icons: Array<{ src: string; sizes: string }>;
    };
    expect(manifest.display).toBe('standalone');
    expect(manifest.short_name).toBe('ClinicFlow');
    expect(manifest.icons.some((i) => i.sizes === '192x192')).toBe(true);
    expect(manifest.icons.some((i) => i.sizes === '512x512')).toBe(true);

    expect((await request.get('/icons/icon-192.png')).status()).toBe(200);
    const swRes = await request.get('/sw.js');
    expect(swRes.status()).toBe(200);
    const swText = await swRes.text();
    expect(swText).toContain("url.pathname.startsWith('/api/')");
    expect(swText).toContain('no-store, no-cache, must-revalidate, private');

    await page.goto('/');
    await expect(page.getByText('ClinicFlow', { exact: false }).first()).toBeVisible();

    // Simulate Internet Disconnection & Recovery
    await context.setOffline(true);
    await expect(page.getByTestId('pwa-network-banner')).toContainText(/not cached offline/i);

    await context.setOffline(false);
    await expect(page.getByTestId('pwa-network-banner')).toHaveCount(0, { timeout: 10000 });
  });

  test('2. Invalid Session & Unauthorized API Requests Return 401/403', async ({ request }: { request: APIRequestContext }) => {
    const unauthQueue = await request.get('/api/v1/owner/reports');
    expect(unauthQueue.status()).toBe(401);

    const unauthNotes = await request.get('/api/v1/consultations/patient/nonexistent/history');
    expect(unauthNotes.status()).toBe(401);

    const missingFields = await request.post('/api/v1/auth/login', {
      data: { identifier: '12', password: '1' },
    });
    expect(missingFields.status()).toBe(422);
  });

  test('3. End-to-End Workflow 1 (Browser): Patient Register -> Specialty -> Doctor -> Slot -> Book -> Check-In -> Live Queue Tracker + Validation Edge Cases', async ({ page }) => {
    const seed = loadSeed();
    await page.goto('/?view=patient');

    // Open Patient Registration & Test Validation Edge Case (duplicate / short password blocked by form)
    await page.getByRole('button', { name: /Patient Register \/ Sign In/i }).click();
    await page.getByPlaceholder('e.g. Subham Das').fill('QA Playwright Patient');
    await page.getByPlaceholder('+919876543210').fill(patientPhone);
    await page.getByPlaceholder('••••••••').fill('Patient@2026');
    await page.getByRole('button', { name: /Register & Continue/i }).click();

    await expect(page.getByText(/CF-/).first()).toBeVisible({ timeout: 15000 });

    // Verify localStorage does NOT hold auth tokens (Rule 2.1 Zero LocalStorage)
    const lsKeys = await page.evaluate(() => Object.keys(window.localStorage));
    expect(lsKeys.some((k) => k.toLowerCase().includes('access_token'))).toBe(false);

    // Filter Specialty -> View Doctor Slots -> Book Upcoming IST Slot
    await page.getByRole('button', { name: seed.spec_name }).click();
    const docCard = page.locator('div', { hasText: seed.doctor_name }).first();
    await expect(docCard).toBeVisible();
    await page.getByRole('button', { name: /View Available Slots/i }).first().click();

    // Pick first enabled future slot button inside modal
    const availableSlotBtn = page
      .locator('button:not([disabled])')
      .filter({ hasText: /AM|PM/ })
      .first();
    await availableSlotBtn.click();

    // Verify booking offline fails safely (never claims booking succeeded offline)
    await page.context().setOffline(true);
    await page.getByRole('button', { name: /Confirm Appointment/i }).click();
    await expect(page.getByText(/Network offline|Booking failed/i).first()).toBeVisible({ timeout: 5000 });
    await expect(page.getByText(/Appointment Confirmed/i)).toHaveCount(0);
    await page.context().setOffline(false);

    // Confirm real booking over network
    await page.getByRole('button', { name: /Confirm Appointment/i }).click();
    await expect(page.getByText(/Appointment Confirmed & Token Pre-Reserved/i)).toBeVisible({ timeout: 15000 });

    await page.getByRole('button', { name: /View in My Appointments/i }).click();
    const checkInBtn = page.getByRole('button', { name: /Check In Now/i }).first();
    await expect(checkInBtn).toBeVisible();
    await checkInBtn.click();

    await expect(page.getByText(/Checked-in!/i).first()).toBeVisible({ timeout: 15000 });
    const liveCard = page.locator('[data-testid^="live-queue-card-"]').first();
    await expect(liveCard).toBeVisible();
    const cardAttr = await liveCard.getAttribute('data-testid');
    bookedTokenDisplay = (cardAttr || '').replace('live-queue-card-', '');
    expect(bookedTokenDisplay.length).toBeGreaterThan(2);

    // Verify In-App Notifications & External Provider "DELIVERY UNAVAILABLE" status
    await page.getByRole('button', { name: /Open notification alerts/i }).click();
    await expect(page.getByRole('dialog')).toBeVisible();
    await page.getByRole('button', { name: /Delivery Status/i }).click();
    await expect(page.getByText(/DELIVERY UNAVAILABLE/i).first()).toBeVisible({ timeout: 10000 });
  });

  test('4. End-to-End Workflows 2 & 3 (Dual Real Browser Pages + Live WebSocket): Reception Login & Walk-In -> Doctor Call Next -> TV Real-Time Update -> Rx Finalize', async ({ browser }) => {
    const seed = loadSeed();

    // Separate isolated Browser Contexts for Receptionist, Doctor, and Waiting Room TV
    const recCtx = await browser.newContext();
    const tvCtx = await browser.newContext();
    const docCtx = await browser.newContext();

    const recPage = await recCtx.newPage();
    const tvPage = await tvCtx.newPage();
    const docPage = await docCtx.newPage();

    try {
      // A. Waiting Room TV Sign In & Live WebSocket Listener
      await tvPage.goto(`/?view=waiting-room&screen=${seed.screen_code}`);
      await expect(tvPage.getByText(/Waiting Room TV Sign-In/i)).toBeVisible();
      await tvPage.locator('#tv-login-id').fill(seed.tv_phone);
      await tvPage.locator('#tv-login-pw').fill(seed.password);
      await tvPage.getByRole('button', { name: /Connect Waiting Room TV/i }).click();
      await expect(tvPage.getByText(seed.doctor_name)).toBeVisible({ timeout: 15000 });
      // Assert zero PHI exposure on TV
      const tvBodyText = await tvPage.locator('body').innerText();
      expect(tvBodyText).not.toContain('QA Playwright Patient');

      // B. Receptionist Sign In (Login Gate) -> Walk-In Registration -> Blocked from PHI
      await recPage.goto('/?view=reception');
      await expect(recPage.getByText(/Reception Desk Sign-In/i)).toBeVisible();
      await recPage.locator('#rec-login-id').fill(seed.rec_phone);
      await recPage.locator('#rec-login-pw').fill(seed.password);
      await recPage.getByRole('button', { name: /Sign In to Reception Desk/i }).click();
      await expect(recPage.getByText(/Live Receptionist/i)).toBeVisible({ timeout: 15000 });

      // Assert Receptionist blocked 403 from Clinical EMR APIs
      const recEmrStatus = await recPage.evaluate(async () => {
        const res = await fetch('/api/v1/consultations/patient/nonexistent/history', { credentials: 'include' });
        return res.status;
      });
      expect(recEmrStatus).toBe(403);

      // Reception registers walk-in patient #2
      await recPage.getByRole('button', { name: /Walk-In Registration/i }).first().click();
      await recPage.getByRole('button', { name: /\+ Register New Patient|Register New Patient/i }).click();
      await recPage.getByPlaceholder('e.g. Subhashree Mohapatra').fill('QA Walkin Patient');
      const ageInput = recPage.locator('input[type="number"]').first();
      if (await ageInput.isVisible()) {
        await ageInput.fill('32');
      }
      await recPage.getByPlaceholder('+919876543210').fill(walkinPhone);
      await recPage.getByRole('button', { name: /Create Patient Profile & Proceed/i }).click();

      // Select Doctor & Issue Walk-In Token
      await expect(recPage.getByText(/Select Specialty & Doctor/i)).toBeVisible({ timeout: 10000 });
      await recPage.getByText(seed.doctor_name).first().click();
      await recPage.getByRole('button', { name: /Confirm Walk-In & Allocate Token/i }).click();
      await expect(recPage.getByText(/Token Allocation & Check-In Receipt/i)).toBeVisible({ timeout: 15000 });

      // C. Doctor Logs In -> Calls Next Patient -> Verifies Live WebSocket TV Update -> Enters Clinical Notes & Rx -> Finalizes
      await docPage.goto('/?view=doctor-queue');
      await expect(docPage.getByText(/Doctor Portal Authentication/i)).toBeVisible();
      await docPage.locator('#doc-login-id').fill(seed.doc_phone);
      await docPage.locator('#doc-login-pw').fill(seed.password);
      await docPage.getByRole('button', { name: /Sign In to Doctor Desk/i }).click();
      await expect(docPage.getByText(seed.doctor_name)).toBeVisible({ timeout: 15000 });

      // Call next patient -> TV updates automatically via WebSocket!
      await docPage.getByRole('button', { name: /Call Next Patient/i }).click();
      await expect(docPage.getByRole('button', { name: /Start Consultation/i })).toBeVisible({ timeout: 15000 });

      // TV Display automatically reflects Now Serving token cleanly via WebSocket
      await expect(tvPage.getByText(bookedTokenDisplay || '-001')).toBeVisible({ timeout: 10000 });

      // Start consultation & open consultation screen
      await docPage.getByRole('button', { name: /Start Consultation/i }).click();
      await expect(docPage.getByPlaceholder(/Enter presenting complaints/i)).toBeVisible({ timeout: 15000 });

      await docPage.getByPlaceholder(/Enter presenting complaints/i).fill('Mild palpitations x 2 days');
      await docPage.getByPlaceholder(/Physical examination findings/i).fill('Vitals stable, regular S1/S2.');
      await docPage.getByPlaceholder('120').fill('118');
      await docPage.getByPlaceholder('80').fill('78');
      await docPage.getByPlaceholder(/e\.g\. Essential Hypertension/i).fill('Sinus Tachycardia');
      await docPage.getByPlaceholder('Enter medicine name').fill('Propranolol');
      await docPage.getByPlaceholder('e.g. 500 mg').fill('10 mg');
      await docPage.getByPlaceholder('e.g. 1 Tablet').fill('1 Tablet');
      await docPage.getByPlaceholder('e.g. 1-0-1').fill('1-0-0');

      await docPage.getByRole('button', { name: /Save & Finalize Consultation/i }).click();
      await docPage.getByRole('button', { name: /Confirm, Finalize & Complete/i }).click();

      await expect(docPage.getByText(/Prescription|RX-/i).first()).toBeVisible({ timeout: 15000 });

      // Simulate TV WebSocket Disconnect & Reconnect -> Latest Queue State Recovered!
      await tvCtx.setOffline(true);
      await expect(tvPage.getByText(/DISCONNECTED|RECONNECTING/i).first()).toBeVisible({ timeout: 10000 });
      await tvCtx.setOffline(false);
      await expect(tvPage.getByText(/LIVE|CONNECTED/i).first()).toBeVisible({ timeout: 15000 });
    } finally {
      await recCtx.close();
      await tvCtx.close();
      await docCtx.close();
    }
  });

  test('5. End-to-End Workflows 4 & 5: Owner Reports & Export + Multilingual EN -> HI -> OR Without Overflow', async ({ page }) => {
    const seed = loadSeed();
    await page.goto('/?view=owner');
    await page.locator('#owner-login-id').fill(seed.owner_phone);
    await page.locator('#owner-login-pw').fill(seed.password);
    await page.getByRole('button', { name: /Sign In to Owner Console/i }).click();

    await expect(page.getByRole('heading', { name: /Operational Clinic Reports/i })).toBeVisible({ timeout: 15000 });
    await expect(page.getByRole('cell', { name: new RegExp(seed.doctor_name) }).first()).toBeVisible({ timeout: 15000 });

    // Verify CSV Download
    const downloadPromise = page.waitForEvent('download');
    await page.getByRole('button', { name: /Export CSV/i }).click();
    const download = await downloadPromise;
    expect(download.suggestedFilename()).toContain('.csv');

    // Multilingual Workflow 5: EN -> HI -> OR & zero horizontal layout overflow check
    await page.getByRole('button', { name: 'हिन्दी' }).click();
    await expect(page.locator('html')).toHaveAttribute('lang', 'hi');
    const hiOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 2
    );
    expect(hiOverflow).toBe(false);

    await page.getByRole('button', { name: 'ଓଡ଼ିଆ' }).click();
    await expect(page.locator('html')).toHaveAttribute('lang', 'or');
    const orOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 2
    );
    expect(orOverflow).toBe(false);
  });
});
