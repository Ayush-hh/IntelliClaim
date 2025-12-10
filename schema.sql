-- schema.sql
-- This DROPS the old DB. Run only if you're okay resetting.
DROP DATABASE IF EXISTS intelli_claim;

CREATE DATABASE intelli_claim;
USE intelli_claim;

-- ==============================
-- 1) customers: filled via signup
-- ==============================
CREATE TABLE customers (
  customer_id      INT AUTO_INCREMENT PRIMARY KEY,
  customer_name    VARCHAR(100) NOT NULL,
  email            VARCHAR(100) NOT NULL UNIQUE,
  password_hash    VARCHAR(255) NOT NULL,
  contact_number   VARCHAR(20),
  dob              DATE,
  gender           VARCHAR(10),
  address          VARCHAR(255)
);

-- ==============================
-- 2) policies: pre-loaded master data
-- ==============================
CREATE TABLE policies (
  policy_number          VARCHAR(20) PRIMARY KEY,
  customer_name          VARCHAR(50),      -- as in your old schema
  policy_type            VARCHAR(30),
  policy_limit           INT,
  premium_amount         INT,
  policy_start_date      DATE,
  policy_end_date        DATE,
  premium_payment_status VARCHAR(20),
  status                 VARCHAR(20)
);

-- SAMPLE Life Insurance Policies (based on your old data)
INSERT INTO policies (
  policy_number, customer_name, policy_type, policy_limit,
  premium_amount, policy_start_date, policy_end_date,
  premium_payment_status, status
) VALUES
  -- Original 5 (unchanged)
  ('LIC12345', 'Priyanshi',     'Life Insurance',  50000,  5000, '2022-01-01', '2032-01-01', 'Paid',   'Active'),
  ('LIC67890', 'Ayush Sharma',  'Life Insurance',  75000,  6500, '2021-06-15', '2031-06-15', 'Paid',   'Active'),
  ('LIC98765', 'Ravi Kumar',    'Life Insurance', 100000,  8000, '2020-09-01', '2030-09-01', 'Unpaid', 'Inactive'),
  ('LIC54321', 'Sneha Kumari',  'Life Insurance',  25000,  3000, '2019-11-10', '2029-11-10', 'Paid',   'Active'),
  ('LIC11122', 'Amit Singh',    'Life Insurance',  90000,  7000, '2023-03-20', '2033-03-20', 'Paid',   'Active'),

  -- New entries (mix of active / inactive / expired / unpaid)
  ('LIC20001', 'Rohit Verma',       'Life Insurance',  60000,  5200, '2019-05-01', '2029-05-01', 'Paid',   'Active'),
  ('LIC20002', 'Kiran Patel',       'Life Insurance', 120000,  9500, '2015-02-10', '2023-02-10', 'Paid',   'Active'),   -- expired
  ('LIC20003', 'Meera Joshi',       'Life Insurance',  45000,  4000, '2021-08-20', '2031-08-20', 'Unpaid', 'Active'),   -- premium unpaid
  ('LIC20004', 'Harsh Gupta',       'Life Insurance',  30000,  2800, '2018-11-30', '2028-11-30', 'Paid',   'Inactive'),
  ('LIC20005', 'Neha Sharma',       'Life Insurance', 150000, 11000, '2020-01-15', '2030-01-15', 'Paid',   'Active'),

  ('LIC20006', 'Sanjay Yadav',      'Life Insurance',  80000,  6200, '2017-03-05', '2027-03-05', 'Unpaid', 'Inactive'),
  ('LIC20007', 'Pooja Rani',        'Life Insurance',  55000,  4800, '2022-07-01', '2032-07-01', 'Paid',   'Active'),
  ('LIC20008', 'Vikram Singh',      'Life Insurance', 200000, 15000, '2016-09-25', '2024-09-25', 'Paid',   'Active'),   -- expired
  ('LIC20009', 'Anjali Nair',       'Life Insurance',  70000,  6000, '2023-04-12', '2033-04-12', 'Pending','Active'),   -- pending treated as unpaid
  ('LIC20010', 'Deepak Mishra',     'Life Insurance',  40000,  3500, '2020-10-18', '2030-10-18', 'Paid',   'Active'),

  ('LIC20011', 'Ritu Kapoor',       'Life Insurance',  90000,  7200, '2014-12-01', '2022-12-01', 'Unpaid', 'Inactive'),
  ('LIC20012', 'Manish Tiwari',     'Life Insurance', 110000,  8800, '2021-02-22', '2031-02-22', 'Paid',   'Active'),
  ('LIC20013', 'Sonia Dutta',       'Life Insurance',  35000,  3100, '2022-06-30', '2032-06-30', 'Paid',   'Active'),
  ('LIC20014', 'Ajay Mehta',        'Life Insurance', 130000, 10200, '2019-01-01', '2029-01-01', 'Unpaid', 'Active'),
  ('LIC20015', 'Shalini Rao',       'Life Insurance',  50000,  4500, '2016-03-20', '2026-03-20', 'Paid',   'Inactive'),

  ('LIC20016', 'Gaurav Jain',       'Life Insurance',  85000,  7000, '2023-01-10', '2033-01-10', 'Paid',   'Active'),
  ('LIC20017', 'Priya Malhotra',    'Life Insurance',  60000,  5200, '2018-05-14', '2028-05-14', 'Pending','Active'),
  ('LIC20018', 'Aditya Desai',      'Life Insurance',  45000,  3900, '2020-09-09', '2030-09-09', 'Paid',   'Active'),
  ('LIC20019', 'Komal Bhosale',     'Life Insurance',  75000,  6300, '2015-07-07', '2023-07-07', 'Paid',   'Inactive'),
  ('LIC20020', 'Nikhil Arora',      'Life Insurance', 160000, 12000, '2022-11-11', '2032-11-11', 'Paid',   'Active'),

  ('LIC20021', 'Rashmi Kulkarni',   'Life Insurance',  28000,  2500, '2019-08-08', '2029-08-08', 'Unpaid', 'Active'),
  ('LIC20022', 'Kunal Srivastava',  'Life Insurance',  95000,  7800, '2017-04-04', '2025-04-04', 'Paid',   'Active'),   -- expired soon
  ('LIC20023', 'Divya Chand',       'Life Insurance',  50000,  4300, '2021-12-12', '2031-12-12', 'Paid',   'Active'),
  ('LIC20024', 'Arjun Reddy',       'Life Insurance', 140000, 10800, '2016-06-01', '2026-06-01', 'Unpaid', 'Inactive'),
  ('LIC20025', 'Isha Aggarwal',     'Life Insurance',  65000,  5600, '2020-01-25', '2030-01-25', 'Paid',   'Active'),

  ('LIC20026', 'Yashwant Chauhan',  'Life Insurance', 115000,  9000, '2018-10-10', '2028-10-10', 'Paid',   'Active'),
  ('LIC20027', 'Tanvi Sethi',       'Life Insurance',  32000,  2900, '2022-09-19', '2032-09-19', 'Pending','Active'),
  ('LIC20028', 'Harpreet Kaur',     'Life Insurance', 125000,  9800, '2015-01-05', '2023-01-05', 'Unpaid', 'Inactive'),
  ('LIC20029', 'Suresh Menon',      'Life Insurance',  42000,  3600, '2023-05-03', '2033-05-03', 'Paid',   'Active'),
  ('LIC20030', 'Bhavya Srivastav',  'Life Insurance', 155000, 11800, '2019-02-02', '2029-02-02', 'Paid',   'Active');

-- ==============================
-- 3) claims: auto-filled by backend (NO manual insert here)
-- ==============================
CREATE TABLE claims (
  claim_id            INT AUTO_INCREMENT PRIMARY KEY,
  policy_number       VARCHAR(20),
  customer_id         INT,              -- logged-in user who filed claim
  claim_amount        INT,
  cause_of_claim      VARCHAR(100),
  incident_date       DATE,
  claim_date          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  documents_submitted VARCHAR(10),
  ai_prediction       VARCHAR(50),
  fraud_score         DECIMAL(5,2),
  status              VARCHAR(20),      -- final decision

  FOREIGN KEY (policy_number) REFERENCES policies(policy_number),
  FOREIGN KEY (customer_id)   REFERENCES customers(customer_id)
);

ALTER TABLE claims MODIFY status VARCHAR(50);