# CNN Powered Smart Parking System
## Final Year Project — Complete Full Stack

---

## Folder Structure

```
cnn_parking/
├── app.py                        ← Main Flask backend (all routes)
├── requirements.txt              ← Install this first
│
├── database/
│   ├── db.py                     ← SQLite DB setup + seed data
│   └── parking.db                ← Auto-created on first run
│
├── model/
│   ├── cnn_model.py              ← CNN detector (OpenCV fallback if no model)
│   ├── train.py                  ← Train CNN on dataset
│   └── parking_cnn.h5            ← Trained model (created after training)
│
└── templates/
    ├── base.html                 ← Shared nav + styles
    ├── auth/
    │   └── login.html            ← Login + Register (single page with tabs)
    ├── user/
    │   ├── dashboard.html        ← User home
    │   ├── prebook.html          ← Book slot with map
    │   └── my_bookings.html      ← Booking history + cancel
    └── admin/
        ├── dashboard.html        ← Admin home + today's bookings
        ├── bookings.html         ← All bookings + search + export
        └── slots.html            ← Slot map + CNN camera detection
```

---

## How to Run

### Step 1 — Install packages
```
pip install -r requirements.txt
```

### Step 2 — Run
```
python app.py
```

### Step 3 — Open browser
```
http://127.0.0.1:5000
```

---

## Login Credentials

| Role  | Email                  | Password  |
|-------|------------------------|-----------|
| Admin | admin@smartpark.com    | admin123  |
| User  | demo@smartpark.com     | demo123   |

Or Register a new account at the login page!

---

## Database Tables

### users
| Column     | Type    | Notes              |
|------------|---------|--------------------|
| id         | INTEGER | Auto PK            |
| name       | TEXT    | Full name          |
| phone      | TEXT    | Phone number       |
| email      | TEXT    | Unique, login key  |
| password   | TEXT    | SHA-256 hashed     |
| role       | TEXT    | 'user' or 'admin'  |
| created_at | TEXT    | Auto timestamp     |

### slots
| Column     | Type    | Notes                          |
|------------|---------|--------------------------------|
| slot_id    | TEXT    | PK (G-01, F1-01, etc.)         |
| floor      | TEXT    | Ground / Floor 1 / Floor 2     |
| status     | TEXT    | available / occupied / booked  |
| updated_at | TEXT    | Auto timestamp                 |

### bookings
| Column         | Type    | Notes            |
|----------------|---------|------------------|
| booking_id     | TEXT    | PK (BK + hex)    |
| user_id        | INTEGER | FK → users       |
| vehicle_number | TEXT    | e.g. TN65XX0000  |
| slot_id        | TEXT    | FK → slots       |
| parking_date   | TEXT    | YYYY-MM-DD       |
| start_time     | TEXT    | HH:MM            |
| end_time       | TEXT    | HH:MM            |
| duration       | REAL    | Hours            |
| amount         | REAL    | ₹ calculated     |
| status         | TEXT    | confirmed/cancelled |
| created_at     | TEXT    | Auto timestamp   |

### cnn_logs
| Column     | Type    | Notes             |
|------------|---------|-------------------|
| id         | INTEGER | Auto PK           |
| slot_id    | TEXT    | Detected slot     |
| prediction | TEXT    | occupied / empty  |
| confidence | REAL    | 0.0 to 1.0        |
| logged_at  | TEXT    | Auto timestamp    |

---

## Features Summary

### User Side
✅ Register + Login (combined page with tabs)
✅ Interactive slot map with colour coding
✅ Pre-book slot (date + time + slot)
✅ Conflict detection (same slot, overlapping time)
✅ Cost calculation (₹30/hr)
✅ My Bookings history with search
✅ Cancel own booking
✅ CNN prediction display
✅ Live slot refresh every 6s

### Admin Side
✅ Dashboard with full stats + revenue
✅ Today's bookings
✅ All bookings with search + status filter
✅ Cancel any booking
✅ Excel export with styled header
✅ CNN slot map (live camera detection)
✅ CNN detection log table
✅ Real-time slot refresh

### CNN Module
✅ OpenCV heuristic (works without training)
✅ TensorFlow CNN (loads if model file exists)
✅ Camera capture in browser (admin slot page)
✅ /api/cnn-detect endpoint
✅ Auto-updates slot status after detection
✅ Logs every detection to cnn_logs table

---

## CNN Training (Optional)

1. Download PKLot dataset:
   https://web.inf.ufpr.br/vri/databases/parking-lot-database/

2. Organise:
   ```
   dataset/train/empty/
   dataset/train/occupied/
   dataset/val/empty/
   dataset/val/occupied/
   ```

3. Install TensorFlow:
   ```
   pip install tensorflow matplotlib
   ```

4. Train:
   ```
   python model/train.py
   ```

5. Model saved to `model/parking_cnn.h5` — auto-loaded by app.

---

## Viva Demo Flow

1. Open http://127.0.0.1:5000 → Login page (tabs)
2. Register new user → Login
3. Dashboard → See live slot map + CNN prediction
4. Pre-Book → Click slot → Enter details → Confirm
5. My Bookings → See booking → Cancel
6. Logout → Login as admin
7. Admin Dashboard → Stats + Today's bookings + Revenue
8. All Bookings → Search → Filter → Export Excel
9. Slot Status → Start Camera → CNN Detect → See result + log
