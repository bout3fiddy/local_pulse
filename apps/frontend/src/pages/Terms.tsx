import { A } from '@solidjs/router';
import { Header, Footer } from '@/components/layout';

const EFFECTIVE_DATE = 'January 2, 2026';
const CONTACT_EMAIL = 'legal@localpulse.app';

function Terms() {
  return (
    <>
      <Header />
      <main class="legal-page">
        <div class="legal-container">
          <header class="legal-header">
            <h1 class="legal-title">Terms of Service</h1>
            <p class="legal-meta">Effective date: {EFFECTIVE_DATE}</p>
          </header>

          <article class="legal-body">
            <section class="legal-section">
              <h2 class="legal-heading">1. Acceptance of Terms</h2>
              <p class="legal-text">
                Welcome to Local Pulse. By accessing or using our event discovery platform
                and related services (the "Service"), you agree to be bound by these Terms
                of Service ("Terms"). If you do not agree to these Terms, please do not
                use the Service.
              </p>
              <p class="legal-text">
                We may modify these Terms at any time. Your continued use of the Service
                after changes constitutes acceptance of the modified Terms.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">2. Description of Service</h2>
              <p class="legal-text">
                Local Pulse is a platform that helps users discover local events through
                poster-based event information. Our Service includes:
              </p>
              <ul class="legal-list">
                <li>Browsing and searching for events by location, type, and genre</li>
                <li>Viewing detailed event information extracted from posters</li>
                <li>Saving and organizing favorite events</li>
                <li>Uploading event posters for processing</li>
                <li>Creating and managing user accounts</li>
              </ul>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">3. User Accounts</h2>

              <h3 class="legal-subheading">Account Registration</h3>
              <p class="legal-text">
                To access certain features, you must create an account. You may register
                using your email address or through third-party authentication providers
                (Google, Spotify, Apple). You agree to provide accurate information and
                keep your account credentials secure.
              </p>

              <h3 class="legal-subheading">Account Responsibility</h3>
              <p class="legal-text">
                You are responsible for all activities that occur under your account.
                Notify us immediately of any unauthorized use. We reserve the right to
                suspend or terminate accounts that violate these Terms.
              </p>

              <h3 class="legal-subheading">Age Requirements</h3>
              <p class="legal-text">
                You must be at least 13 years old to use the Service. By using Local Pulse,
                you represent that you meet this age requirement.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">4. User Content</h2>

              <h3 class="legal-subheading">Content You Upload</h3>
              <p class="legal-text">
                You may upload event posters and other content to the Service ("User Content").
                You retain ownership of your User Content but grant us a worldwide,
                non-exclusive, royalty-free license to use, display, reproduce, and
                distribute your User Content in connection with the Service.
              </p>

              <h3 class="legal-subheading">Content Standards</h3>
              <p class="legal-text">You agree not to upload content that:</p>
              <ul class="legal-list">
                <li>Infringes intellectual property rights of others</li>
                <li>Is fraudulent, misleading, or deceptive</li>
                <li>Is unlawful, harmful, threatening, or harassing</li>
                <li>Contains malware, viruses, or malicious code</li>
                <li>Violates any applicable law or regulation</li>
                <li>Promotes illegal activities or events</li>
              </ul>

              <h3 class="legal-subheading">Content Removal</h3>
              <p class="legal-text">
                We reserve the right to remove any User Content that violates these Terms
                or that we deem inappropriate, without prior notice.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">5. Acceptable Use</h2>
              <p class="legal-text">You agree not to:</p>
              <ul class="legal-list">
                <li>Use the Service for any illegal purpose</li>
                <li>Attempt to gain unauthorized access to our systems</li>
                <li>Interfere with or disrupt the Service or servers</li>
                <li>Use automated means to access the Service without permission</li>
                <li>Impersonate any person or entity</li>
                <li>Harvest or collect user information without consent</li>
                <li>Use the Service to send spam or unsolicited communications</li>
                <li>Circumvent any access controls or usage limits</li>
              </ul>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">6. Intellectual Property</h2>

              <h3 class="legal-subheading">Our Content</h3>
              <p class="legal-text">
                The Service, including its design, features, and content (excluding User
                Content), is owned by Local Pulse and protected by copyright, trademark,
                and other intellectual property laws. You may not copy, modify, distribute,
                or create derivative works without our express permission.
              </p>

              <h3 class="legal-subheading">Event Information</h3>
              <p class="legal-text">
                Event information displayed on the Service is extracted from user-uploaded
                posters and publicly available sources. We do not claim ownership of event
                information and make no guarantees about its accuracy or completeness.
              </p>

              <h3 class="legal-subheading">DMCA and Copyright Claims</h3>
              <p class="legal-text">
                If you believe content on the Service infringes your copyright, please
                contact us at <a href={`mailto:${CONTACT_EMAIL}`} class="legal-link">{CONTACT_EMAIL}</a> with
                a detailed description of the alleged infringement.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">7. Third-Party Services</h2>
              <p class="legal-text">
                The Service may contain links to third-party websites or integrate with
                third-party services (such as authentication providers, ticket vendors,
                or venue websites). We are not responsible for the content, privacy
                practices, or availability of these third-party services.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">8. Disclaimers</h2>

              <h3 class="legal-subheading">Service Availability</h3>
              <p class="legal-text">
                The Service is provided "as is" and "as available" without warranties
                of any kind, express or implied. We do not guarantee that the Service
                will be uninterrupted, secure, or error-free.
              </p>

              <h3 class="legal-subheading">Event Information Accuracy</h3>
              <p class="legal-text">
                We strive to provide accurate event information but cannot guarantee its
                correctness. Event details (dates, times, locations, pricing) may change
                without notice. Always verify event information with official sources
                before making plans.
              </p>

              <h3 class="legal-subheading">No Ticket Sales</h3>
              <p class="legal-text">
                Local Pulse does not sell tickets or process transactions for events.
                Any ticket purchases are made through third-party vendors, and we are
                not responsible for those transactions.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">9. Limitation of Liability</h2>
              <p class="legal-text">
                To the maximum extent permitted by law, Local Pulse and its affiliates,
                officers, employees, and agents shall not be liable for any indirect,
                incidental, special, consequential, or punitive damages arising from
                your use of the Service, including but not limited to:
              </p>
              <ul class="legal-list">
                <li>Loss of data, profits, or business opportunities</li>
                <li>Reliance on event information that proves inaccurate</li>
                <li>Events being cancelled, rescheduled, or changed</li>
                <li>Issues with third-party services or ticket vendors</li>
                <li>Unauthorized access to your account</li>
              </ul>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">10. Indemnification</h2>
              <p class="legal-text">
                You agree to indemnify and hold harmless Local Pulse and its affiliates
                from any claims, damages, losses, or expenses (including legal fees)
                arising from your use of the Service, your User Content, or your violation
                of these Terms.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">11. Termination</h2>
              <p class="legal-text">
                You may stop using the Service at any time. We may suspend or terminate
                your access to the Service at our discretion, without notice, for conduct
                that we believe violates these Terms or is harmful to other users or
                third parties.
              </p>
              <p class="legal-text">
                Upon termination, your right to use the Service ceases immediately.
                Provisions of these Terms that by their nature should survive termination
                shall survive (including intellectual property, disclaimers, and limitations
                of liability).
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">12. Governing Law</h2>
              <p class="legal-text">
                These Terms shall be governed by and construed in accordance with the
                laws of the jurisdiction in which Local Pulse operates, without regard
                to conflict of law principles.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">13. Dispute Resolution</h2>
              <p class="legal-text">
                Any disputes arising from these Terms or your use of the Service shall
                first be attempted to be resolved through good-faith negotiation. If
                resolution cannot be reached, disputes shall be submitted to binding
                arbitration in accordance with applicable arbitration rules.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">14. General Provisions</h2>
              <ul class="legal-list">
                <li>
                  <strong>Entire Agreement:</strong> These Terms, together with our{' '}
                  <A href="/privacy" class="legal-link">Privacy Policy</A>, constitute
                  the entire agreement between you and Local Pulse.
                </li>
                <li>
                  <strong>Severability:</strong> If any provision of these Terms is found
                  unenforceable, the remaining provisions shall continue in effect.
                </li>
                <li>
                  <strong>Waiver:</strong> Our failure to enforce any right or provision
                  shall not constitute a waiver of that right or provision.
                </li>
                <li>
                  <strong>Assignment:</strong> You may not assign your rights under these
                  Terms without our consent. We may assign our rights without restriction.
                </li>
              </ul>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">15. Contact Us</h2>
              <p class="legal-text">
                If you have questions about these Terms of Service, please contact us at:
              </p>
              <p class="legal-text">
                <a href={`mailto:${CONTACT_EMAIL}`} class="legal-link">{CONTACT_EMAIL}</a>
              </p>
            </section>
          </article>
        </div>
      </main>
      <Footer />
    </>
  );
}

export default Terms;
