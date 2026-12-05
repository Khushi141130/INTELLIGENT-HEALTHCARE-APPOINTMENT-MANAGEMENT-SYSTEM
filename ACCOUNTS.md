# Demo accounts

All accounts are **fictional demo data for local use only**. Sign in at http://localhost:5173.
Patients use `@example.com` (a reserved domain), so no real person can receive mail.

| Role | Password |
|---|---|
| Administrator | `Admin@123` |
| Every doctor | `Doctor@123` |
| Every patient | `Patient@123` |

## Administrator

| Name | Email |
|---|---|
| Nisha Reddy | `admin@khushi.health` |

## Doctors (16)

The first 8 come with the app's built-in seed. The last 8 are added by the Khushi Clinic dataset (`datasets/`).

| Name | Email | Specialty | Works | Source |
|---|---|---|---|---|
| Aarav Mehta | `aarav.mehta@khushi.health` | Cardiology | Mon-Fri, 9-1 and 2-5 | seed |
| Priya Nair | `priya.nair@khushi.health` | Cardiology | Mon, Wed, Fri, 2-5 | seed |
| Rohan Iyer | `rohan.iyer@khushi.health` | Dermatology | Tue, Thu, 9-1 and 2-5 | seed |
| Meera Kapoor | `meera.kapoor@khushi.health` | Pediatrics | Mon-Fri, 9-1 | seed |
| Sanjay Rao | `sanjay.rao@khushi.health` | Orthopedics | Mon, Tue, Thu, Fri, 9-1 and 2-5 | seed |
| Anika Sharma | `anika.sharma@khushi.health` | Neurology | Tue-Thu, 9-1 and 2-5 | seed |
| Vikram Desai | `vikram.desai@khushi.health` | General Medicine | Mon-Fri, 9-1 and 2-5 | seed |
| Leela Menon | `leela.menon@khushi.health` | General Medicine | Mon, Wed, Fri, 9-1 | seed |
| Farah Siddiqui | `farah.siddiqui@khushi.health` | General Medicine | Mon-Fri, 9-1 and 2-5 | dataset |
| Arjun Bhat | `arjun.bhat@khushi.health` | General Medicine | Mon, Tue, Thu, Fri, 9-1 and 2-5 | dataset |
| Neha Kulkarni | `neha.kulkarni@khushi.health` | General Medicine | Tue-Thu, 2-5 | dataset |
| Kavya Pillai | `kavya.pillai@khushi.health` | Pediatrics | Mon-Fri, 2-5 | dataset |
| Imran Qureshi | `imran.qureshi@khushi.health` | Pediatrics | Tue, Thu, 9-1 and 2-5 | dataset |
| Tara Fernandes | `tara.fernandes@khushi.health` | Orthopedics | Mon, Wed, Fri, 9-1 and 2-5 | dataset |
| Nikhil Chawla | `nikhil.chawla@khushi.health` | Orthopedics | Tue, Thu, 9-1 | dataset |
| Zoya Mirza | `zoya.mirza@khushi.health` | Dermatology | Mon, Wed, Fri, 9-1 | dataset |

## Patients

### Built-in seed (6)

| Name | Email |
|---|---|
| Ananya Verma | `patient@khushi.health` (the "Patient" demo button) |
| Rahul Joshi | `rahul.joshi@example.com` |
| Sara Khan | `sara.khan@example.com` |
| Dev Patel | `dev.patel@example.com` |
| Isha Gupta | `isha.gupta@example.com` |
| Karan Malhotra | `karan.malhotra@example.com` |

### Khushi Clinic dataset (150)

The full list (name, email, phone, date of birth, age band) is in [`datasets/clinic/patients.csv`](datasets/clinic/patients.csv).
These accounts tell a story in a live demo:

| Persona | Email | Why it is useful |
|---|---|---|
| Deepa Trivedi | `deepa.trivedi4@example.com` | Critical cardiology request with only a one-hour window. The engine cannot place it and says why. Show an **admin override**. |
| Naveen Das | `naveen.das6@example.com` | Has three requests. His routine General Medicine request has waited about 14 days and ranks around #20 of 75, above many higher-urgency requests, because waiting time counts (**anti-starvation**). |
| Lakshmi Pandey | `lakshmi.pandey135@example.com` | Critical dermatology request that tops the queue. |
| Ethan Trivedi | `ethan.trivedi2@example.com` | Child patient (born 2018), the kind of account used for pediatrics. |

Persona states are as loaded. They change once you run the scheduler, so reload the dataset to reset them
(see `datasets/README.md`).
