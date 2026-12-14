import { Building2, Clock, HeartPulse, MapPin, Phone, ShieldPlus, Stethoscope } from "lucide-react";

const SERVICES = [
  {
    title: "Cardiology & Cardiothoracic Care",
    description:
      "Comprehensive outpatient cardiac evaluation, ECG, echocardiography, and preventive heart checkups.",
  },
  {
    title: "Neurology & Neurosurgery",
    description:
      "Specialist consultations for migraine, stroke prevention, epilepsy, and neuro-spine care.",
  },
  {
    title: "Internal Medicine",
    description:
      "Primary adult OPD care for diabetes, hypertension, thyroid disorders, and chronic follow-ups.",
  },
  {
    title: "Orthopaedics & Spine",
    description:
      "Sports injury evaluation, joint care, fracture follow-up, and rehabilitation guidance.",
  },
  {
    title: "Preventive Health Packages",
    description:
      "Curated annual executive, cardiac, senior citizen, and wellness screening packages.",
  },
  {
    title: "24/7 Diagnostics & Laboratory",
    description:
      "Integrated biochemistry, hematology, radiology, and digital lab report delivery.",
  },
];

export function HomePage() {
  return (
    <div className="space-y-12">
      <section className="rounded-2xl bg-gradient-to-br from-[#4c165c] via-brand-600 to-[#8d3aa6] p-8 text-white shadow-sm sm:p-12">
        <p className="text-xs font-semibold uppercase tracking-wider text-brand-100">
          Nepal Mediciti Hospital · Kathmandu Valley
        </p>
        <h1 className="mt-2 max-w-2xl text-3xl font-bold tracking-tight sm:text-4xl">
          Multi-Specialty Healthcare, Centered Around Every Patient
        </h1>
        <p className="mt-3 max-w-2xl text-sm text-brand-50 sm:text-base">
          Located in Sainbu, Bhaisepati, Lalitpur, Nepal Mediciti provides trusted
          outpatient consultations, preventive health packages, and integrated clinical
          diagnostics. Use the chat button at the bottom right anytime for assistance.
        </p>
      </section>

      <section id="about" className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <Building2 className="h-6 w-6 text-brand-600" />
          <h2 className="mt-3 text-base font-semibold text-slate-900">
            NABH-Standard Tertiary Care
          </h2>
          <p className="mt-1 text-xs leading-relaxed text-slate-600">
            Dedicated outpatient centers of excellence with coordinated specialist care
            and digital patient records.
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <Stethoscope className="h-6 w-6 text-teal-600" />
          <h2 className="mt-3 text-base font-semibold text-slate-900">
            Experienced Specialists
          </h2>
          <p className="mt-1 text-xs leading-relaxed text-slate-600">
            Consult across 40+ clinical departments with seamless longitudinal visit and
            prescription continuity.
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <ShieldPlus className="h-6 w-6 text-brand-600" />
          <h2 className="mt-3 text-base font-semibold text-slate-900">
            Connected Diagnostics
          </h2>
          <p className="mt-1 text-xs leading-relaxed text-slate-600">
            On-site laboratory testing, preventive packages, and digital prescriptions
            accessible in one place.
          </p>
        </div>
      </section>

      <section id="services" className="space-y-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Core Outpatient Services</h2>
          <p className="mt-1 text-sm text-slate-600">
            Overview of primary departments and preventive care at Nepal Mediciti.
          </p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {SERVICES.map((svc) => (
            <div
              key={svc.title}
              className="rounded-xl border border-slate-200 bg-white p-5"
            >
              <HeartPulse className="h-5 w-5 text-teal-600" />
              <h3 className="mt-2.5 text-sm font-semibold text-slate-900">
                {svc.title}
              </h3>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
                {svc.description}
              </p>
            </div>
          ))}
        </div>
      </section>

      <section
        id="contact"
        className="grid gap-4 rounded-2xl border border-slate-200 bg-white p-6 sm:grid-cols-3"
      >
        <div className="flex items-start gap-3">
          <MapPin className="mt-0.5 h-5 w-5 shrink-0 text-brand-600" />
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Location</h3>
            <p className="mt-1 text-xs text-slate-600">
              Sainbu, Bhaisepati, Lalitpur Metropolitan City, Nepal
            </p>
          </div>
        </div>
        <div className="flex items-start gap-3">
          <Clock className="mt-0.5 h-5 w-5 shrink-0 text-brand-600" />
          <div>
            <h3 className="text-sm font-semibold text-slate-900">OPD Hours</h3>
            <p className="mt-1 text-xs text-slate-600">
              Sunday – Friday: 8:00 AM – 5:00 PM (Morning & Afternoon Sessions)
            </p>
          </div>
        </div>
        <div className="flex items-start gap-3">
          <Phone className="mt-0.5 h-5 w-5 shrink-0 text-brand-600" />
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Patient Support</h3>
            <p className="mt-1 text-xs text-slate-600">
              +977-1-4217766 · info@nepalmediciti.demo.np
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}
