# Optiolabs Task Management API: A Comprehensive Guide for Frontend Developers

## 1. Introduction & Core Concepts

Welcome to the Optiolabs Task Management API. This document provides a comprehensive, in-depth guide for frontend developers integrating with our powerful backend services. The API is designed to handle complex, long-running data processing tasks asynchronously, allowing you to build responsive and robust user interfaces.

### 1.1. The "Why": Our Asynchronous Philosophy

At its core, the Task Management API is built around an asynchronous, non-blocking architecture. Many of our data operations—such as scraping thousands of articles, enriching data from third-party services, or running complex analysis—can take anywhere from a few seconds to several hours.

A traditional synchronous (request-response) API would force the user to wait, locking up the UI and leading to a poor user experience and potential request timeouts. Our asynchronous model solves this by immediately accepting a task request and allowing the frontend to poll for updates at its own pace.

**Key benefits for the frontend:**

*   **Responsive UI:** The user can continue to interact with the application while tasks run in the background.
*   **No Timeouts:** Long-running processes don't cause HTTP timeouts.
*   **Detailed Progress Tracking:** The frontend can display granular progress, including the current step and percentage complete, giving users clear visibility into what's happening.
*   **Resilience:** If the user closes their browser or loses connection, the task continues to run on the server. They can check its status later.

### 1.2. The Core API Workflow

The entire interaction with the Task API follows a simple, three-stage workflow.

```mermaid
sequenceDiagram
    participant Frontend
    participant API Server
    participant Background Thread

    Frontend->>+API Server: 1. Start Task (POST /api/v1/tasks/start)
    API Server->>Frontend: Responds immediately with Task ID (202 Accepted)
    API Server->>+Background Thread: Initiates task in a background thread
    Note over Background Thread: Task runs asynchronously...

    loop Poll for Status
        Frontend->>+API Server: 2. Get Status (GET /api/v1/tasks/{task_id}/status)
        API Server->>Frontend: Returns current status (running, progress %, step)
    end

    opt Cancel Task (if needed)
        Frontend->>+API Server: Cancel Task (POST /api/v1/tasks/{task_id}/cancel)
        API Server->>Frontend: Confirms cancellation request
        API Server->>Background Thread: Signals cancellation
    end

    Note over Background Thread: Task completes, fails, or is cancelled.

    Frontend->>+API Server: 3. Get Final Status (GET /api/v1/tasks/{task_id}/status)
    API Server->>Frontend: Returns final status (completed/failed/cancelled) and result/error data.
```

**Workflow Steps Explained:**

1.  **Initiate Task:** The frontend sends a `POST` request to `/api/v1/tasks/start` with the `task_type` and its specific `parameters`. The server validates the request, creates a unique `task_id`, and immediately returns it with a `202 Accepted` status. The actual task execution begins in a background thread.
2.  **Poll for Status:** The frontend uses the `task_id` to periodically send `GET` requests to `/api/v1/tasks/{task_id}/status`. The server returns the latest state of the task, including its status (`running`, `completed`, `failed`, `cancelled`), progress percentage, and a description of the current step.
3.  **Cancel Task (Optional):** If needed, the frontend can send a `POST` request to `/api/v1/tasks/{task_id}/cancel` to request graceful cancellation of a running task. The task will stop at the next safe checkpoint.
4.  **Retrieve Result:** Once the task status is `completed`, `failed`, or `cancelled`, the final status response will contain the full `result` payload or a detailed `error` object.

---

## 2. Authentication: A Deep Dive

The Optiolabs API uses a robust, secure, and stateless authentication system based on JSON Web Tokens (JWT). All API endpoints, with the exception of the health check and the authentication endpoints themselves, require a valid JWT for access.

This section provides a comprehensive guide to implementing the entire authentication flow, from initial login to automatic token refreshing and secure logout.

### 2.1. Authentication Architecture Overview

Our system uses two types of tokens to balance security and user experience:

*   **Access Token:** A short-lived JWT (1-hour expiry) that is sent with every API request in the `Authorization` header. Its short lifespan minimizes the risk if it's ever compromised.
*   **Refresh Token:** A long-lived JWT (30-day expiry) returned in the JSON response body. Its purpose is to obtain a new access token when the current one expires, without forcing the user to log in again.

#### Authentication Flow

The diagram below illustrates the complete authentication and token refresh workflow.

```mermaid
sequenceDiagram
    participant User
    participant Frontend
    participant API Server
    participant Database

    User->>+Frontend: Enters credentials (email/password)
    Frontend->>+API Server: 1. POST /api/v1/auth/login with credentials
    API Server->>+Database: Verify credentials
    Database-->>-API Server: User is valid
    API Server->>-Frontend: Responds with Access Token and Refresh Token (both in JSON body)

    Note over Frontend, API Server: User is now logged in. Access token is used for subsequent requests.

    loop For each protected API call
        Frontend->>+API Server: Request with "Authorization: Bearer <access_token>"
        API Server->>API Server: Validate Access Token
        API Server-->>-Frontend: Return requested data
    end

    Note over Frontend, API Server: After 1 hour, the Access Token expires.

    Frontend->>+API Server: Request with expired Access Token
    API Server-->>-Frontend: Respond with 401 Unauthorized error

    Frontend->>+API Server: 2. POST /api/v1/auth/refresh (sends refresh_token in Authorization header)
    API Server->>API Server: Validate Refresh Token
    API Server-->>-Frontend: Respond with a new Access Token

    Frontend->>+API Server: 3. Retry original failed request with new Access Token
    API Server-->>-Frontend: Return requested data successfully

    Note over Frontend, API Server: User session continues seamlessly.

    User->>+Frontend: Clicks "Logout"
    Frontend->>+API Server: 4. POST /api/v1/auth/logout
    API Server->>API Server: Invalidate Refresh Token
    API Server-->>-Frontend: Clear Refresh Token cookie
    Frontend->>Frontend: Clear Access Token from memory/storage
```

### 2.2. Token Management & Security Best Practices

Properly storing and handling tokens on the frontend is critical for security.

*   **Access Token Storage:** The access token should be stored in your application's memory (e.g., a JavaScript variable or state management library like Redux/Vuex). **Avoid using `localStorage` or `sessionStorage`**, as they are vulnerable to Cross-Site Scripting (XSS) attacks.
*   **Refresh Token Storage:** The refresh token should be stored securely in your application. Consider using secure storage mechanisms appropriate for your frontend framework. Be aware that storing in memory means tokens are lost on page refresh, while localStorage/sessionStorage have XSS risks.
*   **Making Authenticated Requests:** For every request to a protected endpoint, you must include the access token in the `Authorization` header.
    ```
    Authorization: Bearer <your_access_token>
    ```
*   **Token Refresh Strategy:** Your application should automatically handle token refreshes. The best practice is a "reactive" approach: when an API call fails with a `401 Unauthorized` error, trigger the refresh flow and then retry the original request with the new token. This is more efficient than proactively refreshing before every call.
*   **Logout:** When a user logs out, you must explicitly call the `/api/v1/auth/logout` endpoint to invalidate the refresh token on the server. On the client side, you must delete the access token from memory.

### 2.3. Authentication Endpoints Reference

These are the endpoints dedicated to the authentication lifecycle.

#### `POST /api/v1/auth/login`

*   **Description:** Authenticates a user with their credentials and returns an access token.
*   **Request Body:**
    ```json
    {
      "email": "user@example.com",
      "password": "your_password"
    }
    ```
*   **Success Response (200 OK):**
    *   Both `access_token` and `refresh_token` are returned in the JSON body.
    ```json
    {
      "success": true,
      "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
      "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
      "expires_in": 3600,
      "user": {
        "email": "user@example.com"
      },
      "login_time": "2023-10-27T10:00:00.123Z"
    }
    ```
*   **Error Response (401 Unauthorized):**
    ```json
    {
      "success": false,
      "error": "Invalid credentials"
    }
    ```

#### `POST /api/v1/auth/refresh`

*   **Description:** Issues a new access token using a valid refresh token.
*   **Headers:** Requires `Authorization: Bearer <refresh_token>` header with the refresh token.
*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
      "expires_in": 3600,
      "refresh_time": "2023-10-27T10:05:00.456Z"
    }
    ```
*   **Error Response (401 Unauthorized):** If the refresh token is missing, invalid, or expired. The user must log in again.
    ```json
    {
      "success": false,
      "error": "Token refresh failed",
      "code": "REFRESH_ERROR"
    }
    ```

#### `GET /api/v1/auth/verify`

*   **Description:** Verifies the validity of the current access token. Useful for checking if the user is still authenticated when the application loads.
*   **Headers:** Requires `Authorization: Bearer <access_token>`.
*   **Success Response (200 OK):**
    ```json
    { "success": true, "message": "Token is valid" }
    ```
*   **Error Response (401 Unauthorized):** If the token is invalid or expired.
    ```json
    { "success": false, "error": "Token is invalid or expired" }
    ```

#### `POST /api/v1/auth/logout`

*   **Description:** Logs the user out by invalidating their refresh token on the server and clearing the cookie.
*   **Request Body:** None.
*   **Success Response (200 OK):**
    ```json
    { "success": true, "message": "Successfully logged out" }
    ```

#### `GET /api/v1/auth/me`

*   **Description:** Retrieves the information of the currently authenticated user.
*   **Headers:** Requires `Authorization: Bearer <access_token>`.
*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "user": {
        "email": "user@example.com"
      }
    }
    ```
*   **Error Response (401 Unauthorized):** If the token is invalid or expired.
    ```json
    {
      "success": false,
      "error": "Failed to retrieve user information",
      "code": "USER_FETCH_ERROR"
    }
    ```

### 2.4. Complete Frontend Integration Example

Here is a comprehensive example using TypeScript and `axios` to create a reusable `AuthService` and an API client with automatic token refreshing.

#### Step 1: Create an `AuthService`

This service will manage the access token and handle login/logout logic.

```typescript
// src/services/AuthService.ts

class AuthService {
  private accessToken: string | null = null;

  getAccessToken(): string | null {
    return this.accessToken;
  }

  setAccessToken(token: string): void {
    this.accessToken = token;
  }

  clearAccessToken(): void {
    this.accessToken = null;
  }

  isLoggedIn(): boolean {
    return !!this.accessToken;
  }
}

export const authService = new AuthService();
```

#### Step 2: Create a configured `axios` instance

This is the core of the automatic refresh logic. We use an `axios` interceptor to add the auth header to requests and handle 401 errors by refreshing the token.

```typescript
// src/services/ApiClient.ts

import axios from 'axios';
import { authService } from './AuthService';

const apiClient = axios.create({
  baseURL: 'http://localhost:5001/api/v1',
  withCredentials: true, // Important! This allows cookies to be sent
});

// Request Interceptor: Add Authorization header
apiClient.interceptors.request.use(
  (config) => {
    const token = authService.getAccessToken();
    if (token) {
      config.headers['Authorization'] = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response Interceptor: Handle token refresh on 401
let isRefreshing = false;
let failedQueue: { resolve: (value: unknown) => void; reject: (reason?: any) => void; }[] = [];

const processQueue = (error: any, token: string | null = null) => {
  failedQueue.forEach(prom => {
    if (error) {
      prom.reject(error);
    } else {
      prom.resolve(token);
    }
  });
  failedQueue = [];
};

apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;

    if (error.response?.status === 401 && !originalRequest._retry) {
      if (isRefreshing) {
        return new Promise(function(resolve, reject) {
          failedQueue.push({ resolve, reject });
        }).then(token => {
          originalRequest.headers['Authorization'] = 'Bearer ' + token;
          return axios(originalRequest);
        }).catch(err => {
          return Promise.reject(err);
        });
      }

      originalRequest._retry = true;
      isRefreshing = true;

      try {
        const { data } = await apiClient.post('/auth/refresh');
        authService.setAccessToken(data.access_token);
        apiClient.defaults.headers.common['Authorization'] = 'Bearer ' + data.access_token;
        processQueue(null, data.access_token);
        return apiClient(originalRequest);
      } catch (refreshError) {
        processQueue(refreshError, null);
        authService.clearAccessToken();
        // Redirect to login page
        window.location.href = '/login';
        return Promise.reject(refreshError);
      } finally {
        isRefreshing = false;
      }
    }

    return Promise.reject(error);
  }
);

export default apiClient;
```

#### Step 3: Use the service and API client in your app

Now you can use these components in your UI framework (e.g., React).

```typescript
// src/components/Login.tsx
import React, { useState } from 'react';
import apiClient from '../services/ApiClient';
import { authService } from '../services/AuthService';

const Login = () => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    try {
      const response = await apiClient.post('/auth/login', { email, password });
      authService.setAccessToken(response.data.access_token);
      // Redirect to dashboard or home page
      window.location.href = '/dashboard';
    } catch (err) {
      setError('Invalid credentials. Please try again.');
    }
  };
  // ... render form
};

// src/components/Dashboard.tsx
import React, { useEffect, useState } from 'react';
import apiClient from '../services/ApiClient';

const Dashboard = () => {
  const [user, setUser] = useState(null);
  const [tasks, setTasks] = useState([]);

  useEffect(() => {
    // Fetch user data and tasks
    apiClient.get('/auth/me').then(res => setUser(res.data.user));
    apiClient.get('/tasks').then(res => setTasks(res.data));
  }, []);
  // ... render dashboard
};
```

### 2.5. Protected vs. Public Endpoints

*   **Protected Endpoints (Require Authentication):**
    *   All `/api/v1/tasks/*` endpoints
    *   All `/api/v1/data/*` endpoints
    *   All `/api/v1/config/*` endpoints
    *   `/api/v1/auth/verify`
    *   `/api/v1/auth/me`
    *   `/api/v1/auth/logout`
*   **Public Endpoints (Do Not Require Authentication):**
    *   `/api/v1/auth/login`
    *   `/api/v1/auth/refresh`
    *   `/health`

### 2.6. Authentication Error Handling & Troubleshooting

| Status Code | Error Message | Scenario | Frontend Action |
| :--- | :--- | :--- | :--- |
| 401 Unauthorized | `Invalid credentials` | User provided wrong email or password during login. | Display an "Invalid credentials" message to the user. Do not specify whether the email or password was wrong. |
| 401 Unauthorized | `Token is invalid or expired` | The access token sent in the `Authorization` header is expired, malformed, or its signature is invalid. | This should be handled automatically by the `axios` interceptor, which will attempt to refresh the token. If the refresh fails, the user is logged out. |
| 401 Unauthorized | `Invalid or expired refresh token` | The refresh token (in the cookie) is invalid or has passed its 30-day expiry. | The refresh attempt will fail. The user must be redirected to the login page to re-authenticate. |
| 400 Bad Request | `Missing email or password` | The login request was sent without the required fields. | This is a client-side validation issue. Ensure your form requires both fields before submitting. |

---

## 3. Data Management

The Data Management API provides comprehensive CRUD (Create, Read, Update, Delete) operations for managing leads, organizations, and other data entities in the system. All endpoints support pagination, search, and filtering capabilities to efficiently handle large datasets.

### 3.1. Authentication Requirements

**Protected Endpoints (Require JWT Authentication):**
- `POST /api/v1/leads` - Create new lead
- `PUT /api/v1/leads/<lead_id>` - Update existing lead
- `DELETE /api/v1/leads/<lead_id>` - Delete lead

**Public Endpoints (No Authentication Required):**
- `GET /api/v1/leads` - Get leads (read-only)
- `GET /api/v1/leads/<lead_id>` - Get specific lead (read-only)
- `GET /api/v1/leads/stats` - Get lead statistics (read-only)
- `GET /api/v1/organizations` - Get organizations (read-only)
- `GET /api/v1/organizations/stats` - Get organization statistics (read-only)

### 3.2. Leads Management

#### `GET /api/v1/leads`

*   **Description:** Retrieves a paginated list of leads with advanced search and filtering capabilities.
*   **Method:** `GET`
*   **Authentication:** Not required
*   **Query Parameters:**
    *   `page` (integer, optional): Page number (default: 1)
    *   `per_page` (integer, optional): Items per page (default: 20, max: 100)
    *   `sort_field` (string, optional): Field to sort by (default: '_id')
    *   `sort_direction` (integer, optional): Sort direction, 1 for ascending, -1 for descending (default: -1)
    *   `search` (string, optional): Search query across multiple fields (name, email, title, description, linkedin_url)
    *   `filter_<field>` (string, optional): Field-specific filters (e.g., `filter_email=example.com`)

*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "data": [
        {
          "_id": "507f1f77bcf86cd799439011",
          "name": "Dr. Jane Smith",
          "email": "jane.smith@university.edu",
          "title": "Principal Investigator",
          "linkedin_url": "https://linkedin.com/in/janesmith",
          "affiliation": "MIT",
          "created_at": "2023-10-27T10:00:00.123Z"
        }
      ],
      "pagination": {
        "current_page": 1,
        "per_page": 20,
        "total_documents": 150,
        "total_pages": 8,
        "has_next": true,
        "has_prev": false
      },
      "retrieved_at": "2023-10-27T10:05:00.456Z"
    }
    ```
*   **Error Response (500 Internal Server Error):**
    ```json
    {
      "success": false,
      "error": "Failed to retrieve leads",
      "message": "Database connection error",
      "code": "LEADS_ERROR"
    }
    ```

#### `GET /api/v1/leads/<lead_id>`

*   **Description:** Retrieves a specific lead by its unique identifier.
*   **Method:** `GET`
*   **Authentication:** Not required
*   **URL Parameters:**
    *   `lead_id` (string, required): The MongoDB ObjectId of the lead

*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "data": {
        "lead": {
          "_id": "507f1f77bcf86cd799439011",
          "name": "Dr. Jane Smith",
          "email": "jane.smith@university.edu",
          "title": "Principal Investigator",
          "linkedin_url": "https://linkedin.com/in/janesmith",
          "affiliation": "MIT",
          "research_interests": ["organ-on-chip", "microfluidics"],
          "created_at": "2023-10-27T10:00:00.123Z",
          "updated_at": "2023-10-27T10:05:00.456Z"
        }
      },
      "retrieved_at": "2023-10-27T10:05:00.456Z"
    }
    ```
*   **Error Response (400 Bad Request):**
    ```json
    {
      "success": false,
      "error": "Invalid lead ID format",
      "code": "INVALID_ID"
    }
    ```
*   **Error Response (404 Not Found):**
    ```json
    {
      "success": false,
      "error": "Lead not found",
      "code": "NOT_FOUND"
    }
    ```

#### `POST /api/v1/leads`

*   **Description:** Creates a new lead in the system.
*   **Method:** `POST`
*   **Authentication:** **Required** - JWT token in Authorization header
*   **Headers:** `Authorization: Bearer <access_token>`
*   **Request Body:**
    ```json
    {
      "name": "Dr. John Doe",
      "email": "john.doe@university.edu",
      "title": "Research Scientist",
      "affiliation": "Stanford University",
      "linkedin_url": "https://linkedin.com/in/johndoe",
      "research_interests": ["bioengineering", "tissue engineering"]
    }
    ```

*   **Success Response (201 Created):**
    ```json
    {
      "success": true,
      "data": {
        "lead": {
          "_id": "507f1f77bcf86cd799439012",
          "name": "Dr. John Doe",
          "email": "john.doe@university.edu",
          "title": "Research Scientist",
          "affiliation": "Stanford University",
          "linkedin_url": "https://linkedin.com/in/johndoe",
          "research_interests": ["bioengineering", "tissue engineering"],
          "created_at": "2023-10-27T10:10:00.789Z"
        }
      }
    }
    ```
*   **Error Response (400 Bad Request):**
    ```json
    {
      "success": false,
      "error": "Invalid JSON"
    }
    ```
*   **Error Response (401 Unauthorized):**
    ```json
    {
      "success": false,
      "error": "Authentication required"
    }
    ```
*   **Error Response (422 Unprocessable Entity):**
    ```json
    {
      "success": false,
      "errors": [
        {
          "field": "email",
          "message": "Invalid email format"
        }
      ]
    }
    ```

#### `PUT /api/v1/leads/<lead_id>`

*   **Description:** Updates an existing lead with new information.
*   **Method:** `PUT`
*   **Authentication:** **Required** - JWT token in Authorization header
*   **Headers:** `Authorization: Bearer <access_token>`
*   **URL Parameters:**
    *   `lead_id` (string, required): The MongoDB ObjectId of the lead to update
*   **Request Body:**
    ```json
    {
      "title": "Senior Research Scientist",
      "research_interests": ["bioengineering", "tissue engineering", "regenerative medicine"]
    }
    ```

*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "data": {
        "lead": {
          "_id": "507f1f77bcf86cd799439012",
          "name": "Dr. John Doe",
          "email": "john.doe@university.edu",
          "title": "Senior Research Scientist",
          "affiliation": "Stanford University",
          "linkedin_url": "https://linkedin.com/in/johndoe",
          "research_interests": ["bioengineering", "tissue engineering", "regenerative medicine"],
          "created_at": "2023-10-27T10:10:00.789Z",
          "updated_at": "2023-10-27T10:15:00.123Z"
        }
      }
    }
    ```
*   **Error Response (400 Bad Request):**
    ```json
    {
      "success": false,
      "error": "Invalid lead ID format"
    }
    ```
*   **Error Response (404 Not Found):**
    ```json
    {
      "success": false,
      "error": "Lead not found"
    }
    ```

#### `DELETE /api/v1/leads/<lead_id>`

*   **Description:** Permanently removes a lead from the system.
*   **Method:** `DELETE`
*   **Authentication:** **Required** - JWT token in Authorization header
*   **Headers:** `Authorization: Bearer <access_token>`
*   **URL Parameters:**
    *   `lead_id` (string, required): The MongoDB ObjectId of the lead to delete

*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "message": "Lead deleted successfully"
    }
    ```
*   **Error Response (400 Bad Request):**
    ```json
    {
      "success": false,
      "error": "Invalid lead ID format"
    }
    ```
*   **Error Response (404 Not Found):**
    ```json
    {
      "success": false,
      "error": "Lead not found"
    }
    ```

#### `GET /api/v1/leads/stats`

*   **Description:** Retrieves statistical information about the leads collection.
*   **Method:** `GET`
*   **Authentication:** Not required

*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "data": {
        "total_leads": 1234,
        "with_email": 890,
        "with_linkedin": 567,
        "email_percentage": 72.1,
        "linkedin_percentage": 45.9
      },
      "retrieved_at": "2023-10-27T10:05:00.456Z"
    }
    ```
*   **Error Response (500 Internal Server Error):**
    ```json
    {
      "success": false,
      "error": "Failed to calculate leads statistics",
      "message": "Database aggregation error",
      "code": "LEADS_STATS_ERROR"
    }
    ```

### 3.3. Organizations Management

#### `GET /api/v1/organizations`

*   **Description:** Retrieves a paginated list of organizations with search and filtering capabilities.
*   **Method:** `GET`
*   **Authentication:** Not required
*   **Query Parameters:** Same as `/api/v1/leads` endpoint

*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "data": [
        {
          "_id": "507f1f77bcf86cd799439013",
          "name": "Massachusetts Institute of Technology",
          "type": "Academic Institution",
          "location": "Cambridge, MA, USA",
          "ror_id": "https://ror.org/042nb2s44",
          "website": "https://web.mit.edu",
          "created_at": "2023-10-27T10:00:00.123Z"
        }
      ],
      "pagination": {
        "current_page": 1,
        "per_page": 20,
        "total_documents": 45,
        "total_pages": 3,
        "has_next": true,
        "has_prev": false
      },
      "retrieved_at": "2023-10-27T10:05:00.456Z"
    }
    ```
*   **Error Response (500 Internal Server Error):**
    ```json
    {
      "success": false,
      "error": "Failed to retrieve organizations",
      "message": "Database connection error",
      "code": "ORGANIZATIONS_ERROR"
    }
    ```

#### `GET /api/v1/organizations/stats`

*   **Description:** Retrieves statistical information about the organizations collection.
*   **Method:** `GET`
*   **Authentication:** Not required

*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "data": {
        "total_organizations": 145,
        "with_ror_id": 98,
        "ror_percentage": 67.6
      },
      "retrieved_at": "2023-10-27T10:05:00.456Z"
    }
    ```
*   **Error Response (500 Internal Server Error):**
    ```json
    {
      "success": false,
      "error": "Failed to calculate organizations statistics",
      "message": "Database aggregation error",
      "code": "ORGANIZATIONS_STATS_ERROR"
    }
    ```

### 3.4. Common Data Patterns

#### Pagination Response Structure
All paginated endpoints return data in this consistent format:
```json
{
  "success": true,
  "data": [...], // Array of data objects
  "pagination": {
    "current_page": 1,
    "per_page": 20,
    "total_documents": 150,
    "total_pages": 8,
    "has_next": true,
    "has_prev": false
  },
  "retrieved_at": "2023-10-27T10:05:00.456Z"
}
```

#### Search and Filtering
- **Text Search**: Use the `search` parameter to search across multiple fields
- **Field Filters**: Use `filter_<fieldname>=value` to filter by specific fields
- **Sorting**: Control sorting with `sort_field` and `sort_direction` parameters
- **Pagination**: Control page size with `per_page` (max 100) and navigate with `page`

#### Error Response Format
All endpoints use a consistent error response structure:
```json
{
  "success": false,
  "error": "Human-readable error message",
  "code": "ERROR_CODE", // Optional
  "message": "Additional technical details" // Optional
}
```

---

## 4. Configuration Management

The Configuration Management API provides endpoints for retrieving and managing application configuration settings. These endpoints allow frontend applications to access system configuration, feature flags, and API endpoint information.

### 4.1. Authentication Requirements

**Public Endpoints (No Authentication Required):**
- `GET /api/v1/config` - Get basic configuration settings
- `PUT /api/v1/config` - Update configuration (read-only validation)
- `GET /api/v1/configuration` - Get comprehensive frontend configuration

### 4.2. Configuration Endpoints

#### `GET /api/v1/config`

*   **Description:** Retrieves all configuration settings including environment variables (with sensitive data masked) and application configuration.
*   **Method:** `GET`
*   **Authentication:** Not required
*   **Use Case:** Backend services or admin interfaces that need access to system configuration details.

*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "config": {
        "environment_variables": {
          "database": {
            "MONGO_URI": {
              "display_value": "[CONFIGURED]",
              "data_type": "string",
              "is_sensitive": true
            }
          },
          "api_keys": {
            "GOOGLE_API_KEY": {
              "display_value": "[CONFIGURED]",
              "data_type": "string",
              "is_sensitive": true
            },
            "PROXYCURL_API_KEY": {
              "display_value": "[NOT SET]",
              "data_type": "string",
              "is_sensitive": true
            }
          }
        },
        "application_config": {
          "database": {
            "name": "optobiolabs_leads",
            "collections": {
              "leads": "leads_collection",
              "organizations": "organizations_collection"
            }
          },
          "scrapers": {
            "shared": {
              "user_agent": "OptobioLabs-Scraper/1.0",
              "requests_timeout_seconds": 30,
              "retry_max_attempts": 3
            }
          },
          "api": {
            "host": "0.0.0.0",
            "port": 5001,
            "debug": false
          },
          "feature_flags": {
            "profile_discovery": true,
            "connection_detection": true,
            "proxycurl_enrichment": true,
            "organization_linking": true
          },
          "scoring": {
            "weights": {
              "completeness": 0.3,
              "relevance": 0.4,
              "recency": 0.3
            }
          }
        }
      },
      "retrieved_at": "2023-12-01T12:00:00Z"
    }
    ```

*   **Error Response (500 Internal Server Error):**
    ```json
    {
      "success": false,
      "error": "Failed to retrieve configuration",
      "message": "Configuration loading error",
      "code": "CONFIG_RETRIEVAL_ERROR"
    }
    ```

#### `PUT /api/v1/config`

*   **Description:** Validates configuration update data. Note: This endpoint operates in read-only mode and does not persist changes in the API-only architecture.
*   **Method:** `PUT`
*   **Authentication:** Not required
*   **Use Case:** Configuration validation and testing without affecting the live system.

*   **Request Body:**
    ```json
    {
      "environment_variables": {
        "api_keys": {
          "GOOGLE_API_KEY": {
            "display_value": "[CONFIGURED]",
            "data_type": "string",
            "is_sensitive": true
          }
        }
      },
      "application_config": {
        "feature_flags": {
          "profile_discovery": false,
          "connection_detection": true
        }
      }
    }
    ```

*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "message": "Configuration validated (read-only mode)",
      "note": "Changes not persisted in API-only architecture",
      "updated_at": "2023-12-01T12:05:00Z"
    }
    ```

*   **Error Response (400 Bad Request):**
    ```json
    {
      "success": false,
      "error": "Request body must be JSON",
      "code": "INVALID_REQUEST"
    }
    ```

*   **Error Response (400 Bad Request - Validation Error):**
    ```json
    {
      "success": false,
      "error": "Invalid configuration data",
      "validation_errors": [
        "Unknown configuration section: invalid_section",
        "Section 'environment_variables' must be an object"
      ],
      "code": "VALIDATION_ERROR"
    }
    ```

#### `GET /api/v1/configuration`

*   **Description:** Retrieves comprehensive application configuration specifically designed for frontend consumption. Includes API endpoints, feature flags, system information, and sanitized configuration data.
*   **Method:** `GET`
*   **Authentication:** Not required
*   **Use Case:** Frontend applications that need to configure themselves based on backend capabilities and settings.

*   **Success Response (200 OK):**
    ```json
    {
      "version": "1.0.0",
      "apiEndpoints": {
        "leads": "http://localhost:5001/api/v1/leads",
        "organizations": "http://localhost:5001/api/v1/organizations",
        "articles": "http://localhost:5001/api/v1/articles",
        "analytics": "http://localhost:5001/api/v1/analysis",
        "config": "http://localhost:5001/api/v1/configuration",
        "stats": "http://localhost:5001/api/v1/stats",
        "health": "http://localhost:5001/api/v1/health",
        "pipelines": "http://localhost:5001/api/v1/pipelines",
        "tasks": "http://localhost:5001/api/v1/tasks",
        "events": "http://localhost:5001/api/v1/events",
        "data": "http://localhost:5001/api/v1/data"
      },
      "featureFlags": {
        "profile_discovery": true,
        "connection_detection": true,
        "proxycurl_enrichment": true,
        "organization_linking": true
      },
      "environment_variables": {
        "database_configured": true,
        "api_keys_configured": {
          "google": true,
          "proxycurl": false
        }
      },
      "application_config": {
        "database": {
          "name": "optobiolabs_leads",
          "collections": ["leads", "organizations", "articles"]
        },
        "scrapers": {
          "user_agent": "OptobioLabs-Scraper/1.0",
          "requests_timeout_seconds": 30,
          "retry_max_attempts": 3
        },
        "api": {
          "host": "0.0.0.0",
          "port": 5001,
          "debug": false
        },
        "feature_flags": {
          "profile_discovery": true,
          "connection_detection": true,
          "proxycurl_enrichment": true,
          "organization_linking": true
        }
      },
      "system_info": {
        "mongodb_collections": {
          "active_collections": {
            "leads": "leads_collection",
            "organizations": "organizations_collection"
          },
          "database_name": "optobiolabs_leads"
        },
        "api_endpoints_count": 13,
        "configuration_last_updated": "2023-12-01T12:00:00Z"
      }
    }
    ```

*   **Error Response (500 Internal Server Error):**
    ```json
    {
      "success": false,
      "error": "Failed to retrieve comprehensive configuration",
      "message": "System configuration error",
      "code": "COMPREHENSIVE_CONFIG_ERROR"
    }
    ```

### 4.3. Configuration Endpoint Disambiguation

The configuration API provides two distinct types of endpoints:

#### `/api/v1/config` vs `/api/v1/configuration`

**`/api/v1/config` (Basic Configuration Management):**
- **Purpose:** System-level configuration access and management
- **Target Audience:** Backend services, admin tools, system monitoring
- **Data Format:** Raw configuration structure with sensitive data masking
- **Features:** Supports both GET (retrieve) and PUT (validate) operations
- **Security:** Sensitive information is masked but structure is preserved

**`/api/v1/configuration` (Frontend Configuration):**
- **Purpose:** Frontend application configuration and bootstrapping
- **Target Audience:** Frontend applications, mobile apps, client-side tools
- **Data Format:** Processed, frontend-friendly configuration with computed values
- **Features:** Read-only, includes dynamic API endpoints and system status
- **Security:** Only non-sensitive information relevant to frontend operation

### 4.4. Common Configuration Patterns

#### Feature Flags Usage
```javascript
// Example: Using feature flags from /api/v1/configuration
const config = await fetch('/api/v1/configuration').then(r => r.json());

if (config.featureFlags.profile_discovery) {
  // Enable profile discovery UI components
  showProfileDiscoveryButton();
}

if (config.featureFlags.proxycurl_enrichment) {
  // Enable data enrichment features
  enableEnrichmentOptions();
}
```

#### Dynamic API Endpoint Configuration
```javascript
// Example: Configuring API client with dynamic endpoints
const config = await fetch('/api/v1/configuration').then(r => r.json());

const apiClient = {
  leads: config.apiEndpoints.leads,
  organizations: config.apiEndpoints.organizations,
  analytics: config.apiEndpoints.analytics
};

// Use configured endpoints
const leads = await fetch(`${apiClient.leads}?page=1`);
```

#### Environment Status Checking
```javascript
// Example: Checking system readiness
const config = await fetch('/api/v1/configuration').then(r => r.json());

if (!config.environment_variables.database_configured) {
  showDatabaseConfigurationError();
}

if (!config.environment_variables.api_keys_configured.google) {
  disableGoogleIntegrationFeatures();
}
```

---

## 5. Pipeline Management API

The Pipeline Management API provides endpoints for discovering, executing, and monitoring data processing pipelines. This API supports simplified pipeline execution for API-only architecture, allowing frontend applications to trigger and monitor various data collection and processing operations.

### 5.1. Authentication Requirements

**Public Endpoints (No Authentication Required):**
- `GET /api/v1/pipelines` - Get available pipelines
- `GET /api/v1/pipelines/status` - Get execution status (all)
- `GET /api/v1/pipelines/status/<execution_id>` - Get specific execution status
- `POST /api/v1/pipelines/validate` - Validate pipeline request

**Protected Endpoints (Require JWT Authentication):**
- `POST /api/v1/pipelines/run` - Start pipeline execution
- `POST /api/v1/pipelines/stop/<execution_id>` - Stop execution

### 5.2. Pipeline Discovery

#### `GET /api/v1/pipelines`

*   **Description:** Retrieves a list of all available pipelines and scripts that can be executed through the API.
*   **Method:** `GET`
*   **Authentication:** Not required
*   **Use Case:** Frontend applications can use this to populate pipeline selection interfaces and display available operations to users.

*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "data": {
        "components": {
          "scrapers": [
            {
              "id": "pubmed",
              "name": "PubMed Scraper",
              "description": "Scrape research articles from PubMed",
              "estimated_time": "10-30 minutes",
              "status": "available"
            },
            {
              "id": "arxiv",
              "name": "ArXiv Scraper",
              "description": "Scrape research articles from ArXiv",
              "estimated_time": "5-15 minutes",
              "status": "available"
            }
          ],
          "pipelines": [
            {
              "id": "lead_generation",
              "name": "Lead Generation Pipeline",
              "description": "Complete lead generation pipeline",
              "estimated_time": "30-60 minutes",
              "status": "available"
            },
            {
              "id": "data_enrichment",
              "name": "Data Enrichment Pipeline",
              "description": "Enrich existing leads with additional data",
              "estimated_time": "15-30 minutes",
              "status": "available"
            }
          ],
          "analysis": [
            {
              "id": "profile_analysis",
              "name": "Profile Analysis",
              "description": "Analyze researcher profiles",
              "estimated_time": "5-10 minutes",
              "status": "available"
            }
          ]
        },
        "standalone": {
          "data_processing": [
            {
              "id": "data_cleanup",
              "name": "Data Cleanup",
              "description": "Clean and normalize database records",
              "estimated_time": "10-20 minutes",
              "status": "available"
            }
          ]
        }
      },
      "retrieved_at": "2023-12-01T12:00:00Z"
    }
    ```

*   **Error Response (500 Internal Server Error):**
    ```json
    {
      "success": false,
      "error": "Failed to retrieve available pipelines",
      "message": "Pipeline configuration error",
      "code": "PIPELINES_RETRIEVAL_ERROR"
    }
    ```

### 5.3. Pipeline Execution

#### `POST /api/v1/pipelines/run`

*   **Description:** Starts execution of a specified pipeline or script. This endpoint creates an execution record and initiates the pipeline in the background.
*   **Method:** `POST`
*   **Authentication:** **Required** - JWT token in Authorization header
*   **Headers:** `Authorization: Bearer <access_token>`
*   **Use Case:** Trigger data collection, processing, or analysis pipelines based on user selection.

*   **Request Body:**
    ```json
    {
      "script_type": "component",
      "script_id": "pubmed",
      "mode": "full",
      "additional_args": ["--verbose", "--dry-run"]
    }
    ```

*   **Request Parameters:**
    *   `script_type` (string, required): Type of script to execute. Valid values: `"component"`, `"standalone"`
    *   `script_id` (string, required): Identifier of the specific script to run (e.g., `"pubmed"`, `"arxiv"`, `"data_cleanup"`)
    *   `mode` (string, optional): Execution mode for standalone scripts
    *   `additional_args` (array[string], optional): Additional command-line arguments for the script

*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "execution_id": "component_pubmed_1701432000",
      "script_name": "PubMed Scraper",
      "estimated_time": "10-30 minutes",
      "status": "running",
      "started_at": "2023-12-01T12:00:00Z",
      "message": "Pipeline execution started (API-only mode - no actual processing)"
    }
    ```

*   **Error Response (400 Bad Request - Missing Parameters):**
    ```json
    {
      "success": false,
      "error": "script_type and script_id are required",
      "code": "MISSING_PARAMETERS"
    }
    ```

*   **Error Response (400 Bad Request - Invalid Script Type):**
    ```json
    {
      "success": false,
      "error": "script_type must be \"component\" or \"standalone\"",
      "code": "INVALID_SCRIPT_TYPE"
    }
    ```

*   **Error Response (400 Bad Request - Invalid Script):**
    ```json
    {
      "success": false,
      "error": "Unknown script: component/invalid_script",
      "code": "INVALID_SCRIPT"
    }
    ```

*   **Error Response (401 Unauthorized):**
    ```json
    {
      "success": false,
      "error": "Authentication required"
    }
    ```

### 5.4. Pipeline Monitoring

#### `GET /api/v1/pipelines/status`

*   **Description:** Retrieves the status of all running and recent pipeline executions.
*   **Method:** `GET`
*   **Authentication:** Not required
*   **Use Case:** Dashboard views showing all pipeline activity and system status.

*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "data": {
        "active_executions": [
          {
            "execution_id": "component_pubmed_1701432000",
            "script_type": "component",
            "script_id": "pubmed",
            "script_name": "PubMed Scraper",
            "status": "running",
            "start_time": "2023-12-01T12:00:00Z",
            "estimated_time": "10-30 minutes",
            "progress": 45,
            "is_active": true
          }
        ],
        "recent_history": [
          {
            "execution_id": "component_arxiv_1701428400",
            "script_type": "component",
            "script_id": "arxiv",
            "script_name": "ArXiv Scraper",
            "status": "completed",
            "start_time": "2023-12-01T11:00:00Z",
            "end_time": "2023-12-01T11:15:00Z",
            "estimated_time": "5-15 minutes",
            "progress": 100,
            "is_active": false
          }
        ],
        "total_active": 1,
        "total_history": 10
      },
      "retrieved_at": "2023-12-01T12:30:00Z"
    }
    ```

*   **Error Response (500 Internal Server Error):**
    ```json
    {
      "success": false,
      "error": "Failed to retrieve execution status",
      "message": "Status retrieval error",
      "code": "STATUS_ERROR"
    }
    ```

#### `GET /api/v1/pipelines/status/<execution_id>`

*   **Description:** Retrieves detailed status information for a specific pipeline execution.
*   **Method:** `GET`
*   **Authentication:** Not required
*   **URL Parameters:**
    *   `execution_id` (string, required): The unique execution identifier returned from the run endpoint

*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "data": {
        "execution_id": "component_pubmed_1701432000",
        "script_type": "component",
        "script_id": "pubmed",
        "script_name": "PubMed Scraper",
        "mode": "full",
        "additional_args": ["--verbose"],
        "status": "running",
        "start_time": "2023-12-01T12:00:00Z",
        "end_time": null,
        "duration": null,
        "estimated_time": "10-30 minutes",
        "progress": 65,
        "is_active": true
      },
      "retrieved_at": "2023-12-01T12:30:00Z"
    }
    ```

*   **Success Response - Completed Execution (200 OK):**
    ```json
    {
      "success": true,
      "data": {
        "execution_id": "component_arxiv_1701428400",
        "script_type": "component",
        "script_id": "arxiv",
        "script_name": "ArXiv Scraper",
        "status": "completed",
        "start_time": "2023-12-01T11:00:00Z",
        "end_time": "2023-12-01T11:15:00Z",
        "duration": 900.5,
        "estimated_time": "5-15 minutes",
        "progress": 100,
        "is_active": false
      },
      "retrieved_at": "2023-12-01T12:30:00Z"
    }
    ```

*   **Error Response (404 Not Found):**
    ```json
    {
      "success": false,
      "error": "Execution component_invalid_123 not found",
      "code": "NOT_FOUND"
    }
    ```

### 5.5. Pipeline Control

#### `POST /api/v1/pipelines/stop/<execution_id>`

*   **Description:** Requests graceful termination of a running pipeline execution.
*   **Method:** `POST`
*   **Authentication:** **Required** - JWT token in Authorization header
*   **Headers:** `Authorization: Bearer <access_token>`
*   **URL Parameters:**
    *   `execution_id` (string, required): The unique execution identifier of the pipeline to stop

*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "message": "Execution stopped successfully",
      "execution_id": "component_pubmed_1701432000",
      "stopped_at": "2023-12-01T12:35:00Z"
    }
    ```

*   **Error Response (404 Not Found):**
    ```json
    {
      "success": false,
      "error": "Execution component_invalid_123 not found or not running",
      "execution_id": "component_invalid_123",
      "code": "NOT_FOUND"
    }
    ```

*   **Error Response (401 Unauthorized):**
    ```json
    {
      "success": false,
      "error": "Authentication required"
    }
    ```

### 5.6. Pipeline Validation

#### `POST /api/v1/pipelines/validate`

*   **Description:** Validates a pipeline execution request without actually running it. Useful for form validation and parameter checking.
*   **Method:** `POST`
*   **Authentication:** Not required
*   **Request Body:** Same format as the `/run` endpoint

*   **Request Body:**
    ```json
    {
      "script_type": "component",
      "script_id": "pubmed"
    }
    ```

*   **Success Response - Valid Request (200 OK):**
    ```json
    {
      "success": true,
      "valid": true,
      "script_config": {
        "id": "pubmed",
        "name": "PubMed Scraper",
        "description": "Scrape research articles from PubMed",
        "estimated_time": "10-30 minutes"
      },
      "validated_at": "2023-12-01T12:00:00Z"
    }
    ```

*   **Success Response - Invalid Request (200 OK):**
    ```json
    {
      "success": true,
      "valid": false,
      "error": "Unknown script: component/invalid_script",
      "validated_at": "2023-12-01T12:00:00Z"
    }
    ```

*   **Error Response (400 Bad Request):**
    ```json
    {
      "success": false,
      "error": "Request body must be JSON",
      "code": "INVALID_REQUEST"
    }
    ```

### 5.7. Pipeline Types Reference

#### Available Component Scripts
- **`pubmed`**: PubMed Scraper - Retrieves research articles from PubMed database
- **`arxiv`**: ArXiv Scraper - Retrieves pre-print articles from ArXiv
- **`lead_generation`**: Lead Generation Pipeline - Complete lead discovery and processing
- **`data_enrichment`**: Data Enrichment Pipeline - Enhances existing lead data
- **`profile_analysis`**: Profile Analysis - Analyzes researcher profiles and connections

#### Available Standalone Scripts
- **`data_cleanup`**: Data Cleanup - Normalizes and cleans database records

### 5.8. Pipeline Integration Patterns

#### Basic Pipeline Execution Flow
```javascript
// 1. Get available pipelines
const pipelines = await fetch('/api/v1/pipelines').then(r => r.json());

// 2. Start pipeline execution
const execution = await fetch('/api/v1/pipelines/run', {
  method: 'POST',
  headers: {
    'Authorization': `Bearer ${token}`,
    'Content-Type': 'application/json'
  },
  body: JSON.stringify({
    script_type: 'component',
    script_id: 'pubmed'
  })
}).then(r => r.json());

// 3. Poll for status updates
const pollStatus = async (executionId) => {
  const status = await fetch(`/api/v1/pipelines/status/${executionId}`)
    .then(r => r.json());
  
  if (status.data.status === 'running') {
    console.log(`Progress: ${status.data.progress}%`);
    setTimeout(() => pollStatus(executionId), 3000);
  } else {
    console.log('Pipeline completed:', status.data.status);
  }
};

pollStatus(execution.execution_id);
```

#### Pipeline Validation Before Execution
```javascript
// Validate parameters before running
const validation = await fetch('/api/v1/pipelines/validate', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    script_type: 'component',
    script_id: 'pubmed'
  })
}).then(r => r.json());

if (validation.valid) {
  // Proceed with execution
  console.log('Configuration valid:', validation.script_config);
} else {
  // Show validation error
  console.error('Invalid configuration:', validation.error);
}
```

---

## 6. Analysis API

The Analysis API provides endpoints for data field analysis and statistics generation. This API supports the frontend Analysis tab by offering insights into collection field metadata and statistical summaries.

### 6.1. Authentication Requirements

**Public Endpoints (No Authentication Required):**
- `GET /api/v1/analysis/<collection>/fields` - Get field metadata
- `GET /api/v1/analysis/<collection>/<field>/stats` - Get field statistics

### 6.2. Collection Field Analysis

#### `GET /api/v1/analysis/<collection>/fields`

*   **Description:** Retrieves field metadata for a specified collection, including field names and inferred data types.
*   **Method:** `GET`
*   **Authentication:** Not required
*   **URL Parameters:**
    *   `collection` (string, required): Collection name. Valid values: `"leads"`, `"organizations"`, `"articles"`
*   **Use Case:** Frontend applications can use this to discover available fields for analysis and filtering.

*   **Success Response (200 OK):**
    ```json
    [
      {
        "name": "name",
        "type": "string"
      },
      {
        "name": "email",
        "type": "string"
      },
      {
        "name": "organization_links",
        "type": "array"
      },
      {
        "name": "proxycurl_person_data",
        "type": "object"
      }
    ]
    ```

*   **Error Response (400 Bad Request):**
    ```json
    {
      "success": false,
      "error": "Invalid collection name. Must be one of: [\"leads\", \"organizations\", \"articles\"]",
      "code": "INVALID_COLLECTION"
    }
    ```

*   **Error Response (404 Not Found):**
    ```json
    {
      "success": false,
      "error": "Collection research_articles not found",
      "code": "COLLECTION_NOT_FOUND"
    }
    ```

*   **Error Response (500 Internal Server Error):**
    ```json
    {
      "success": false,
      "error": "Failed to retrieve collection fields",
      "message": "Database connection error",
      "code": "FIELDS_RETRIEVAL_ERROR"
    }
    ```

### 6.3. Field Statistics Analysis

#### `GET /api/v1/analysis/<collection>/<field>/stats`

*   **Description:** Generates statistical analysis for a specific field within a collection, including total counts, unique values, and top value distributions.
*   **Method:** `GET`
*   **Authentication:** Not required
*   **URL Parameters:**
    *   `collection` (string, required): Collection name. Valid values: `"leads"`, `"organizations"`, `"articles"`
    *   `field` (string, required): Field name to analyze (must exist in the collection)

*   **Success Response (200 OK):**
    ```json
    {
      "total_count": 1234,
      "unique_count": 567,
      "top_values": [
        {
          "value": "example@university.edu",
          "count": 45
        },
        {
          "value": "researcher@institute.org",
          "count": 32
        },
        {
          "value": "scientist@lab.com",
          "count": 28
        }
      ]
    }
    ```

*   **Error Response (400 Bad Request):**
    ```json
    {
      "success": false,
      "error": "Invalid collection name. Must be one of: [\"leads\", \"organizations\", \"articles\"]",
      "code": "INVALID_COLLECTION"
    }
    ```

*   **Error Response (404 Not Found - Collection):**
    ```json
    {
      "success": false,
      "error": "Collection research_articles not found",
      "code": "COLLECTION_NOT_FOUND"
    }
    ```

*   **Error Response (404 Not Found - Field):**
    ```json
    {
      "success": false,
      "error": "Field \"invalid_field\" not found or has no data in collection leads",
      "code": "FIELD_NOT_FOUND"
    }
    ```

*   **Error Response (500 Internal Server Error):**
    ```json
    {
      "success": false,
      "error": "Failed to retrieve field statistics",
      "message": "Aggregation pipeline error",
      "code": "STATS_RETRIEVAL_ERROR"
    }
    ```

### 6.4. Supported Collections

#### Collection Mapping
- **`leads`** → `leads` collection
- **`organizations`** → `organizations` collection
- **`articles`** → `research_articles` collection

#### Common Field Types
- **`string`**: Text fields (names, emails, URLs)
- **`number`**: Numeric fields (counts, scores, IDs)
- **`boolean`**: True/false fields
- **`array`**: List fields (tags, connections, links)
- **`object`**: Complex nested data structures

### 6.5. Analysis Integration Patterns

#### Frontend Field Discovery
```javascript
// Get available fields for analysis
const getCollectionFields = async (collection) => {
  const response = await fetch(`/api/v1/analysis/${collection}/fields`);
  const fields = await response.json();
  
  // Filter by field type for specific UI components
  const stringFields = fields.filter(f => f.type === 'string');
  const arrayFields = fields.filter(f => f.type === 'array');
  
  return { stringFields, arrayFields };
};
```

#### Statistical Analysis Workflow
```javascript
// Analyze field statistics
const analyzeField = async (collection, fieldName) => {
  const response = await fetch(`/api/v1/analysis/${collection}/${fieldName}/stats`);
  const stats = await response.json();
  
  // Use stats for visualization
  console.log(`Field "${fieldName}" has ${stats.unique_count} unique values`);
  console.log('Top values:', stats.top_values.slice(0, 5));
  
  return stats;
};
```

---

## 7. Events API (Server-Sent Events)

The Events API provides real-time communication between the server and frontend applications using Server-Sent Events (SSE). This enables live updates without the need for constant polling.

### 7.1. Authentication Requirements

**Public Endpoints (No Authentication Required):**
- `GET /api/v1/events/stream` - Server-Sent Events stream

### 7.2. Real-time Event Streaming

#### `GET /api/v1/events/stream`

*   **Description:** Establishes a Server-Sent Events (SSE) connection for real-time updates. Currently provides heartbeat functionality to maintain connection stability.
*   **Method:** `GET`
*   **Authentication:** Not required
*   **Response Type:** `text/event-stream`
*   **Use Case:** Real-time dashboards, live status updates, and push notifications to frontend applications.

*   **Connection Response:**
    ```
    Content-Type: text/event-stream
    Cache-Control: no-cache
    Connection: keep-alive
    
    : heartbeat
    
    : heartbeat
    
    ```

*   **Connection Behavior:**
    - Sends heartbeat comments every 15 seconds to maintain connection
    - Automatically handles client disconnections
    - Connection remains open until client closes it
    - No authentication required (consistent with other GET endpoints)

### 7.3. SSE Integration Patterns

#### Basic SSE Client Implementation
```javascript
// Establish SSE connection
const connectToEventStream = () => {
  const eventSource = new EventSource('/api/v1/events/stream');
  
  eventSource.onopen = () => {
    console.log('SSE connection established');
  };
  
  eventSource.onmessage = (event) => {
    console.log('Received event:', event.data);
    // Handle real-time updates here
  };
  
  eventSource.onerror = (error) => {
    console.error('SSE connection error:', error);
    // Implement reconnection logic if needed
  };
  
  return eventSource;
};
```

#### SSE Connection Management
```javascript
// Robust SSE client with reconnection
class SSEClient {
  constructor(url) {
    this.url = url;
    this.eventSource = null;
    this.reconnectAttempts = 0;
    this.maxReconnectAttempts = 5;
  }
  
  connect() {
    this.eventSource = new EventSource(this.url);
    
    this.eventSource.onopen = () => {
      console.log('Connected to SSE stream');
      this.reconnectAttempts = 0;
    };
    
    this.eventSource.onerror = () => {
      this.handleError();
    };
  }
  
  handleError() {
    if (this.reconnectAttempts < this.maxReconnectAttempts) {
      setTimeout(() => {
        this.reconnectAttempts++;
        this.connect();
      }, Math.pow(2, this.reconnectAttempts) * 1000);
    }
  }
  
  disconnect() {
    if (this.eventSource) {
      this.eventSource.close();
      this.eventSource = null;
    }
  }
}
```

### 7.4. Future Event Types

The current implementation provides heartbeat functionality. Future enhancements may include:

- **Pipeline Status Updates**: Real-time pipeline execution progress
- **Data Change Notifications**: Live updates when data is modified
- **System Health Alerts**: Immediate notification of system issues
- **User Activity Feeds**: Real-time collaboration updates

---

## 8. Health Check API

The Health Check API provides system monitoring and status verification endpoints for ensuring API availability and database connectivity.

### 8.1. Authentication Requirements

**Public Endpoints (No Authentication Required):**
- `GET /api/v1/health` - API health check

### 8.2. System Health Monitoring

#### `GET /api/v1/health`

*   **Description:** Provides a comprehensive health check of the API service, including database connectivity and system status information.
*   **Method:** `GET`
*   **Authentication:** Not required
*   **Use Case:** Load balancer health checks, monitoring systems, uptime verification, and system status dashboards.

*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "status": "healthy",
      "timestamp": "2023-12-01T12:00:00.000000",
      "database": "optobiolabs_leads"
    }
    ```

*   **Response Fields:**
    - `success` (boolean): Always `true` for successful health checks
    - `status` (string): System health status (`"healthy"`)
    - `timestamp` (string): UTC timestamp of the health check in ISO format
    - `database` (string): Name of the connected MongoDB database

### 8.3. Health Check Integration Patterns

#### Basic Health Check Monitoring
```javascript
// Simple health check function
const checkAPIHealth = async () => {
  try {
    const response = await fetch('/api/v1/health');
    const health = await response.json();
    
    if (health.success && health.status === 'healthy') {
      console.log('API is healthy');
      return true;
    } else {
      console.warn('API health check failed:', health);
      return false;
    }
  } catch (error) {
    console.error('Health check request failed:', error);
    return false;
  }
};
```

#### Continuous Health Monitoring
```javascript
// Health monitoring service
class HealthMonitor {
  constructor(interval = 30000) { // 30 seconds default
    this.interval = interval;
    this.isHealthy = null;
    this.listeners = [];
    this.intervalId = null;
  }
  
  start() {
    this.intervalId = setInterval(async () => {
      const healthy = await this.checkHealth();
      
      if (healthy !== this.isHealthy) {
        this.isHealthy = healthy;
        this.notifyListeners(healthy);
      }
    }, this.interval);
  }
  
  stop() {
    if (this.intervalId) {
      clearInterval(this.intervalId);
      this.intervalId = null;
    }
  }
  
  async checkHealth() {
    try {
      const response = await fetch('/api/v1/health');
      return response.ok;
    } catch {
      return false;
    }
  }
  
  onStatusChange(callback) {
    this.listeners.push(callback);
  }
  
  notifyListeners(healthy) {
    this.listeners.forEach(callback => callback(healthy));
  }
}
```

#### Health Status UI Integration
```javascript
// React component for health status
const HealthStatus = () => {
  const [isHealthy, setIsHealthy] = useState(null);
  
  useEffect(() => {
    const monitor = new HealthMonitor();
    monitor.onStatusChange(setIsHealthy);
    monitor.start();
    
    return () => monitor.stop();
  }, []);
  
  return (
    <div className={`health-status ${isHealthy ? 'healthy' : 'unhealthy'}`}>
      API Status: {isHealthy ? '🟢 Healthy' : '🔴 Unhealthy'}
    </div>
  );
};
```

---

## 9. Statistics API

The Statistics API provides comprehensive data analytics and metrics for the research pipeline system, offering insights into data completeness, collection statistics, and system trends.

### 9.1. Authentication Requirements

**Public Endpoints (No Authentication Required):**
- `GET /api/v1/stats` - Get comprehensive statistics
- `GET /api/v1/stats/summary` - Get summary statistics
- `GET /api/v1/stats/collections` - Get collection-specific statistics
- `GET /api/v1/stats/trends` - Get trending statistics

### 9.2. Comprehensive Statistics

#### `GET /api/v1/stats`

*   **Description:** Retrieves comprehensive pipeline statistics including data counts, completeness metrics, and system status information.
*   **Method:** `GET`
*   **Authentication:** Not required
*   **Use Case:** Detailed analytics dashboards, data quality reports, and comprehensive system overviews.

*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "data": {
        "database_status": "connected",
        "calculated_at": "2023-12-01T12:00:00.000000Z",
        "stats": {
          "total_researchers": 1234,
          "total_organizations": 456,
          "total_articles": 7890,
          "leads_with_email": 890,
          "missing_email_count": 344,
          "missing_email_percentage": 27.85,
          "leads_with_linkedin": 567,
          "leads_with_org_links": 789,
          "enriched_leads": 234,
          "recent_articles": 45,
          "data_completeness": {
            "total_leads": 1234,
            "email_completeness": 72.15,
            "linkedin_completeness": 45.93,
            "organization_completeness": 63.95,
            "overall_completeness": 60.68
          },
          "pipeline_status": {
            "database_connected": true,
            "collections_available": 3,
            "last_updated": "2023-12-01T12:00:00.000000Z",
            "pipeline_health": "healthy"
          }
        }
      },
      "retrieved_at": "2023-12-01T12:00:00.000000Z"
    }
    ```

*   **Error Response (500 Internal Server Error):**
    ```json
    {
      "success": false,
      "error": "Failed to calculate statistics",
      "message": "Database aggregation error",
      "code": "STATS_CALCULATION_ERROR"
    }
    ```

### 9.3. Summary Statistics

#### `GET /api/v1/stats/summary`

*   **Description:** Provides quick summary statistics for dashboard overview displays with essential metrics only.
*   **Method:** `GET`
*   **Authentication:** Not required
*   **Use Case:** Dashboard widgets, overview cards, and quick system status checks.

*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "data": {
        "total_researchers": 1234,
        "total_organizations": 456,
        "total_articles": 7890,
        "data_completeness_percentage": 72.5,
        "recent_activity": 45,
        "pipeline_health": "healthy"
      },
      "retrieved_at": "2023-12-01T12:00:00.000000Z"
    }
    ```

*   **Error Response (500 Internal Server Error):**
    ```json
    {
      "success": false,
      "error": "Failed to calculate summary statistics",
      "message": "Database connection error",
      "code": "SUMMARY_STATS_ERROR"
    }
    ```

### 9.4. Collection-Specific Statistics

#### `GET /api/v1/stats/collections`

*   **Description:** Retrieves detailed statistics for each data collection, including document counts and quality metrics.
*   **Method:** `GET`
*   **Authentication:** Not required
*   **Use Case:** Collection-specific analysis, data quality monitoring, and detailed collection management.

*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "data": {
        "collections": {
          "leads": {
            "total_documents": 1234,
            "with_email": 890,
            "with_linkedin": 567,
            "email_percentage": 72.15
          },
          "organizations": {
            "total_documents": 456,
            "with_ror_id": 234,
            "ror_percentage": 51.32
          },
          "research_articles": {
            "total_documents": 7890,
            "recent_count": 45
          }
        }
      },
      "retrieved_at": "2023-12-01T12:00:00.000000Z"
    }
    ```

*   **Error Response (500 Internal Server Error):**
    ```json
    {
      "success": false,
      "error": "Failed to calculate collection statistics",
      "message": "Collection access error",
      "code": "COLLECTION_STATS_ERROR"
    }
    ```

### 9.5. Trending Statistics

#### `GET /api/v1/stats/trends`

*   **Description:** Provides time-based trending statistics and growth metrics over specified periods.
*   **Method:** `GET`
*   **Authentication:** Not required
*   **Use Case:** Trend analysis, growth tracking, and temporal data insights.

*   **Success Response (200 OK):**
    ```json
    {
      "success": true,
      "data": {
        "trends": {
          "new_leads_last_7_days": 0,
          "new_organizations_last_7_days": 0,
          "articles_processed_last_7_days": 0,
          "enrichment_rate_last_30_days": 0.0
        },
        "period": "last_30_days",
        "note": "Trend tracking requires creation date fields in collections"
      },
      "retrieved_at": "2023-12-01T12:00:00.000000Z"
    }
    ```

*   **Error Response (500 Internal Server Error):**
    ```json
    {
      "success": false,
      "error": "Failed to calculate trend statistics",
      "message": "Trend calculation error",
      "code": "TREND_STATS_ERROR"
    }
    ```

### 9.6. Statistics Integration Patterns

#### Dashboard Statistics Loading
```javascript
// Load statistics for dashboard
const loadDashboardStats = async () => {
  try {
    // Load summary stats for quick overview
    const summaryResponse = await fetch('/api/v1/stats/summary');
    const summary = await summaryResponse.json();
    
    // Load detailed stats for charts
    const detailedResponse = await fetch('/api/v1/stats');
    const detailed = await detailedResponse.json();
    
    return {
      summary: summary.data,
      detailed: detailed.data.stats,
      completeness: detailed.data.stats.data_completeness
    };
  } catch (error) {
    console.error('Failed to load dashboard statistics:', error);
    return null;
  }
};
```

#### Collection Analytics
```javascript
// Analyze collection statistics
const analyzeCollections = async () => {
  const response = await fetch('/api/v1/stats/collections');
  const data = await response.json();
  
  if (data.success) {
    const collections = data.data.collections;
    
    // Calculate collection health scores
    const healthScores = Object.entries(collections).map(([name, stats]) => ({
      collection: name,
      total: stats.total_documents,
      completeness: stats.email_percentage || stats.ror_percentage || 100,
      health: calculateHealthScore(stats)
    }));
    
    return healthScores;
  }
  
  return [];
};

const calculateHealthScore = (stats) => {
  // Custom logic for health scoring based on your metrics
  if (stats.email_percentage) {
    return stats.email_percentage > 70 ? 'good' : 'needs_improvement';
  }
  return 'unknown';
};
```

#### Real-time Statistics Updates
```javascript
// Statistics monitoring service
class StatsMonitor {
  constructor(updateInterval = 60000) { // 1 minute default
    this.interval = updateInterval;
    this.callbacks = new Map();
    this.intervalId = null;
  }
  
  start() {
    this.intervalId = setInterval(async () => {
      const stats = await this.fetchAllStats();
      this.notifyCallbacks(stats);
    }, this.interval);
  }
  
  async fetchAllStats() {
    const [summary, detailed, collections, trends] = await Promise.all([
      fetch('/api/v1/stats/summary').then(r => r.json()),
      fetch('/api/v1/stats').then(r => r.json()),
      fetch('/api/v1/stats/collections').then(r => r.json()),
      fetch('/api/v1/stats/trends').then(r => r.json())
    ]);
    
    return { summary, detailed, collections, trends };
  }
  
  subscribe(component, callback) {
    this.callbacks.set(component, callback);
  }
  
  unsubscribe(component) {
    this.callbacks.delete(component);
  }
  
  notifyCallbacks(stats) {
    this.callbacks.forEach(callback => callback(stats));
  }
  
  stop() {
    if (this.intervalId) {
      clearInterval(this.intervalId);
      this.intervalId = null;
    }
  }
}
```

---

## 10. Task Management API

This section provides the technical details for task management endpoints.

### 4.1. `POST /api/v1/tasks/start`

This is the primary endpoint for initiating any new task.

*   **Method:** `POST`
*   **Description:** Starts a new asynchronous task.
*   **Body:** JSON object containing the task type and its parameters.
    ```json
    {
      "task_type": "string",
      "parameters": {
        "param1": "value1",
        "param2": 123
      }
    }
    ```
*   **Success Response (202 Accepted):**
    ```json
    {
      "task_id": "a1b2c3d4-e5f6-7890-1234-567890abcdef",
      "status": "running"
    }
    ```
*   **Error Response (400 Bad Request):** If `task_type` is invalid or parameters fail validation.
    ```json
    {
      "success": false,
      "error": "Invalid maxResult parameter '99999'. Must be integer between 1-10000."
    }
    ```

### 4.2. `GET /api/v1/tasks/{task_id}/status`

Retrieves the current status and progress of a specific task.

*   **Method:** `GET`
*   **Description:** Poll this endpoint to get updates on a running task or retrieve the final result.
*   **URL Parameters:**
    *   `task_id` (string, required): The UUID of the task.
*   **Success Response (200 OK):**
    *   The response object contains the complete state of the task. See section [5. Comprehensive Response Schema](#5-comprehensive-response-schema) for a full breakdown.
    ```json
    {
        "task_id": "a1b2c3d4-e5f6-7890-1234-567890abcdef",
        "task_type": "pubmed",
        "parameters": { "maxResult": 100 },
        "status": "running",
        "progress": 45,
        "current_step": "Processing paper 45 of 100",
        "result": null,
        "error": null,
        "created_at": "2023-10-27T10:00:00.123Z",
        "completed_at": null,
        "last_updated": "2023-10-27T10:05:14.456Z"
    }
    ```
*   **Error Response (404 Not Found):** If the `task_id` does not exist.
    ```json
    {
        "success": false,
        "error": "Task not found"
    }
    ```

### 4.3. `POST /api/v1/tasks/{task_id}/cancel`

Requests the cancellation of a currently running task.

*   **Method:** `POST`
*   **Description:** Attempts to gracefully stop a running task. The task will stop at the next safe checkpoint.
*   **URL Parameters:**
    *   `task_id` (string, required): The UUID of the task to cancel.
*   **Success Response (200 OK):**
    ```json
    {
        "success": true,
        "message": "Task cancellation requested."
    }
    ```
*   **Error Response (404 Not Found):** If the `task_id` does not exist.

### 4.4. `GET /api/v1/tasks`

Retrieves a list of all currently active and recently completed tasks stored in memory.

*   **Method:** `GET`
*   **Description:** Useful for an admin dashboard or for restoring task status views if the frontend state is lost.
*   **Success Response (200 OK):**
    ```json
    [
        {
            "task_id": "a1b2c3d4-e5f6-7890-1234-567890abcdef",
            "task_type": "pubmed",
            "status": "running",
            "progress": 75,
            ...
        },
        {
            "task_id": "b2c3d4e5-f6a7-8901-2345-67890abcdef1",
            "task_type": "arxiv",
            "status": "completed",
            "progress": 100,
            ...
        }
    ]
    ```

---

## 6. Comprehensive Response Schema

The object returned by the `GET /api/v1/tasks/{task_id}/status` endpoint is the single source of truth for a task's state.

```typescript
interface TaskStatus {
  /**
   * The unique identifier for the task.
   * @format uuid
   * @example "a1b2c3d4-e5f6-7890-1234-567890abcdef"
   */
  task_id: string;

  /**
   * The type of the task being executed.
   * @enum ["pubmed", "arxiv", "author_publications", "proxycurl_enrichment", "organization_linking", "connection_detection"]
   */
  task_type: string;

  /**
   * The parameters that were passed to the task on creation.
   * This is useful for displaying context in the UI.
   */
  parameters: Record<string, any>;

  /**
   * The current lifecycle status of the task.
   * - `running`: The task is currently being executed.
   * - `completed`: The task finished successfully. The `result` field will be populated.
   * - `failed`: The task terminated due to an error. The `error` field will be populated.
   * - `cancelled`: The task was stopped by a user request.
   * @enum ["running", "completed", "failed", "cancelled"]
   */
  status: 'running' | 'completed' | 'failed' | 'cancelled';

  /**
   * The completion progress of the task, as an integer from 0 to 100.
   * @type integer
   * @minimum 0
   * @maximum 100
   */
  progress: number;

  /**
   * A human-readable string describing the current operation.
   * This can be displayed directly in the UI to give the user context.
   * @example "Processing paper 45 of 100"
   * @example "Enriching lead 12 of 50"
   */
  current_step: string;

  /**
   * The successful output of the task. This field is `null` until the task is `completed`.
   * The structure of this object depends on the `task_type`. See the detailed Task Type sections for schemas.
   */
  result: Record<string, any> | null;

  /**
   * A description of the error if the task has `failed`. This field is `null` otherwise.
   */
  error: string | null;

  /**
   * The ISO 8601 timestamp for when the task was created.
   * @format date-time
   */
  created_at: string;

  /**
   * The ISO 8601 timestamp for when the task finished (completed, failed, or was cancelled).
   * This field is `null` while the task is `running`.
   * @format date-time
   */
  completed_at: string | null;

  /**
   * The ISO 8601 timestamp for when the task's status was last updated.
   * Useful for determining if the task is stale.
   * @format date-time
   */
  last_updated: string;
}
```

---

## 7. Task Type Deep Dive

This section provides the specific details for each of the 6 task types.

### 6.1. Task: `pubmed`

*   **What it does:** Scrapes scientific articles from the PubMed database based on a keyword query and date range. It then parses the article data (title, authors, abstract, etc.) and stores it in the `articles` collection in our database. It also creates or updates records for the authors in the `authors` collection.
*   **Business Context:** This is the primary mechanism for discovering new research and identifying potential leads (researchers) in specific fields of interest. It's the first step in our data acquisition pipeline.
*   **Expected Outcome:** New documents in the `articles` and `authors` MongoDB collections. The task result payload provides a summary of the operation.
*   **Performance:** Highly dependent on the number of articles requested (`maxResult`). A request for 100 articles may take 1-2 minutes. A request for 10,000 articles can take over an hour. The API is rate-limited by PubMed, so performance is steady.

#### 5.1.1. Parameters

| Parameter | Type | Required | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `query` | string | No | (from config) | The keyword query to search on PubMed. **Why:** This allows the user to target specific research areas, techniques, or competitors. If not provided, it uses the default query from `scrapers_config.json`. |
| `maxResult` | integer | No | 1000 | The maximum number of articles to retrieve. **Why:** This provides a crucial control to limit the scope and duration of the scrape. The valid range is `1` to `10000`. |
| `maxAgeMonth` | integer | No | 12 | The maximum age of articles to retrieve, in months. **Why:** This keeps the data fresh and relevant, focusing on recent publications. The valid range is `1` to `120`. |

**Example `parameters` object:**
```json
{
  "query": "(\"organ-on-a-chip\" OR \"microfluidics\") AND (\"liver\" OR \"hepatic\")",
  "maxResult": 500,
  "maxAgeMonth": 6
}
```
*This example would find up to 500 articles published in the last 6 months related to liver-on-a-chip technologies.*

#### 5.1.2. Response `result` Schema

When the `pubmed` task is `completed`, the `result` field in the status response will contain:

```json
{
  "message": "PubMed scraping completed successfully",
  "articles_found": 487,
  "articles_processed": 487
}
```

*   `articles_found` (integer): The total number of articles matching the query criteria found on PubMed.
*   `articles_processed` (integer): The number of articles successfully saved to the database. This may be less than `articles_found` if the task was cancelled or encountered non-fatal errors.

### 5.2. Task: `arxiv`

*   **What it does:** Scrapes pre-print articles from the ArXiv database. Similar to the PubMed scraper, it parses and stores article and author data.
*   **Business Context:** ArXiv provides access to cutting-edge research often months before it appears in peer-reviewed journals. This task allows us to stay ahead of the curve and identify emerging trends and researchers.
*   **Expected Outcome:** New documents in the `articles` and `authors` collections.
*   **Performance:** Generally faster than PubMed per-article, but subject to ArXiv's API rate limits. A scrape of 1,000 articles typically takes 5-10 minutes.

#### 5.2.1. Parameters

| Parameter | Type | Required | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `query` | string | No | (from config) | The keyword query for ArXiv. Supports ArXiv's advanced query syntax. **Why:** Allows for fine-grained searches within specific categories (e.g., `cat:q-bio.BM`). |
| `maxArticles` | integer | No | 1000 | The maximum number of articles to retrieve. **Why:** Controls the scope of the scrape. Valid range: `1` to `10000`. |
| `sortBy` | string | No | "relevance" | The sorting criterion. **Why:** Allows users to prioritize results by relevance or recency. Valid values: `"relevance"`, `"lastUpdatedDate"`, `"submittedDate"`. |
| `sortOrder` | string | No | "descending" | The sort order. **Why:** Standard sorting control. Valid values: `"ascending"`, `"descending"`. |

**Example `parameters` object:**
```json
{
  "query": "cat:q-bio.NC AND (neurons OR neural)",
  "maxArticles": 200,
  "sortBy": "submittedDate",
  "sortOrder": "descending"
}
```
*This example would find the 200 most recently submitted articles in the "Neurons and Cognition" category that mention "neurons" or "neural".*

#### 5.2.2. Response `result` Schema

```json
{
  "message": "ArXiv scraping completed successfully",
  "articles_found": 200,
  "articles_processed": 200
}
```
*The fields are identical in meaning to the `pubmed` task result.*

### 5.3. Task: `author_publications`

*   **What it does:** This is a more targeted scraper. Instead of a general keyword search, it iterates through the authors already in our database, searches for *new* publications by them on PubMed and ArXiv, and adds them to our system.
*   **Business Context:** This task is crucial for keeping our existing lead data up-to-date. It helps us track the ongoing work of researchers we've already identified, ensuring we don't miss their latest publications.
*   **Expected Outcome:** Existing documents in the `authors` collection are updated with new `contributed_articles`. New articles are added to the `articles` collection.
*   **Performance:** Can be very long-running, as it may iterate through thousands of authors. The duration is proportional to the number of authors in the database. Progress is tracked per-author.

#### 5.3.1. Parameters

| Parameter | Type | Required | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `maxArticlesPerSource` | integer | No | 10 | For each author, the max number of new articles to fetch from each source (PubMed/ArXiv). **Why:** Prevents a single prolific author from dominating the scrape time. Valid range: `1` to `100`. |
| `authorLimit` | integer | No | null (all) | The maximum number of authors from the database to process. **Why:** Allows for running the task on a smaller subset for testing or targeted updates. If `null`, it processes all authors. |
| `enablePubmed` | boolean | No | true | Whether to search for new publications on PubMed. **Why:** Allows disabling a source if it's not needed. |
| `enableArxiv` | boolean | No | true | Whether to search for new publications on ArXiv. **Why:** Allows disabling a source if it's not needed. |

**Example `parameters` object:**
```json
{
  "maxArticlesPerSource": 5,
  "authorLimit": 500
}
```
*This example would process up to 500 authors from the database and fetch a maximum of 5 new articles for each of them from both PubMed and ArXiv.*

#### 5.3.2. Response `result` Schema

```json
{
  "message": "Author Publications scraping completed successfully",
  "authors_processed": 500,
  "total_articles_found": 152
}
```
*   `authors_processed` (integer): The number of authors whose publications were checked.
*   `total_articles_found` (integer): The total number of new articles found and saved across all processed authors.

### 5.4. Task: `proxycurl_enrichment`

*   **What it does:** This task uses the third-party ProxyCurl API to enrich our data. It takes leads from our `leads` collection and organizations from our `organizations` collection, looks them up on LinkedIn via ProxyCurl, and adds a wealth of information (job history, education, company details, etc.) back into our database.
*   **Business Context:** This is a key data enhancement step. It turns a name and a potential email into a rich profile, providing deep context on a lead's background, experience, and connections. This is vital for scoring and qualifying leads.
*   **Expected Outcome:** Documents in the `leads` and `organizations` collections are updated with new nested objects: `proxycurl_person_data` and `proxycurl_company_data`.
*   **Performance:** This task is rate-limited by our ProxyCurl subscription. It is processed in batches. The duration depends on the number of records to enrich and the batch size. Progress is tracked by the number of leads and organizations processed.

#### 5.4.1. Parameters

| Parameter | Type | Required | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `batchSize` | integer | No | 10 | The number of profiles to process in a single batch. **Why:** Batching improves efficiency and helps manage API credits. Valid range: `1` to `100`. |
| `maxBatches` | integer | No | null (all) | The maximum number of batches to process. **Why:** Limits the total number of records enriched in a single run, useful for controlling costs. |
| `maxLeads` | integer | No | null (all) | The maximum number of leads to enrich in total. **Why:** A more direct way to control cost and scope. |
| `enablePersons` | boolean | No | true | Whether to enrich data for people (leads). **Why:** Allows running the task only for companies if needed. |
| `enableCompanies` | boolean | No | true | Whether to enrich data for organizations. **Why:** Allows running the task only for people if needed. |

**Example `parameters` object:**
```json
{
  "batchSize": 20,
  "maxLeads": 1000,
  "enableCompanies": false
}
```
*This example would enrich up to 1000 leads in batches of 20, and would skip enriching any organization data.*

#### 5.4.2. Response `result` Schema

```json
{
  "message": "ProxyCurl enrichment completed successfully",
  "leads_processed": 1000,
  "leads_enriched": 854,
  "organizations_processed": 0,
  "organizations_enriched": 0,
  "total_processed": 1000,
  "total_enriched": 854
}
```
*   `leads_processed` (integer): Total leads attempted.
*   `leads_enriched` (integer): Leads successfully enriched with ProxyCurl data.
*   `organizations_processed` (integer): Total organizations attempted.
*   `organizations_enriched` (integer): Organizations successfully enriched.
*   `total_processed` (integer): Sum of leads and organizations processed.
*   `total_enriched` (integer): Sum of leads and organizations successfully enriched.

### 5.5. Task: `organization_linking`

*   **What it does:** This task is an AI-powered service that standardizes organization data. It reads the affiliation strings from lead profiles (e.g., "MIT", "Mass General Hospital", "Massachusetts Institute of Technology") and intelligently links them to a single, canonical organization record in the `organizations` collection. It can create new organization records if a match isn't found.
*   **Business Context:** Data from scrapers is often messy. This task cleans and structures our organizational data, preventing duplicates and ensuring that all researchers from the same institution are correctly grouped. This is essential for analyzing collaborations and understanding the landscape of research institutions.
*   **Expected Outcome:** `organization_links` array in `leads` documents is populated. New documents may be created in the `organizations` collection.
*   **Performance:** This is a batch-processing task that involves AI calls, so it can be time-consuming. Progress is tracked by the number of affiliations processed.

#### 5.5.1. Parameters

| Parameter | Type | Required | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `batchSize` | integer | No | 100 | The number of affiliations to process in a single batch. **Why:** Controls the granularity of the process. Valid range: `1` to `1000`. |
| `maxBatches` | integer | No | null (all) | The maximum number of batches to process. **Why:** Limits the scope of the run. |
| `maxAffiliations` | integer | No | null (all) | The maximum number of affiliations to process in total. **Why:** A direct control on the run's size. |
| `confidenceThreshold` | float | No | 0.7 | The minimum AI confidence score (0.0-1.0) required to automatically link an affiliation to an organization. **Why:** This is a critical tuning parameter to balance accuracy and automation. Lower values will link more affiliations but may have more errors. Higher values are more conservative. |
| `enableRorLookup` | boolean | No | true | Whether to use the ROR (Research Organization Registry) API to help validate and enrich organization data. **Why:** ROR is a definitive database of research orgs and greatly improves matching accuracy. |

**Example `parameters` object:**
```json
{
  "batchSize": 200,
  "confidenceThreshold": 0.85
}
```
*This example processes affiliations in batches of 200 and will only create links if the AI is at least 85% confident in the match.*

#### 5.5.2. Response `result` Schema

```json
{
  "message": "Organization Linking completed successfully",
  "affiliations_processed": 1254,
  "organizations_created": 32,
  "links_created": 1189,
  "batches_processed": 7
}
```
*   `affiliations_processed` (integer): Total number of individual affiliation strings processed.
*   `organizations_created` (integer): Number of new canonical organization records created.
*   `links_created` (integer): Number of links created between leads and organizations.
*   `batches_processed` (integer): Number of batches completed.

### 5.6. Task: `connection_detection`

*   **What it does:** This AI-powered task analyzes relationships between all the leads in our database. It looks for evidence of connections, such as being co-authors on the same paper, working at the same lab at the same time, or being listed as colleagues on a lab website.
*   **Business Context:** Understanding the network of connections between researchers is a massive strategic advantage. It helps us identify influential research hubs, map out collaborative networks, and find new leads through existing connections.
*   **Expected Outcome:** The `connections` array in `leads` documents is populated with links to other leads.
*   **Performance:** This is potentially the most computationally intensive task. It involves comparing many leads to many other leads. It runs in batches and its duration is highly dependent on the number of leads in the system.

#### 5.6.1. Parameters

| Parameter | Type | Required | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `batchSize` | integer | No | 100 | The number of personnel records to process in a single batch. **Why:** Controls the granularity of the process. Valid range: `1` to `1000`. |
| `maxBatches` | integer | No | null (all) | The maximum number of batches to process. **Why:** Limits the scope of the run. |
| `maxPersonnel` | integer | No | null (all) | The maximum number of people to analyze in total. **Why:** A direct control on the run's size. |
| `confidenceThreshold` | float | No | 0.7 | The minimum AI confidence score (0.0-1.0) required to automatically create a connection. **Why:** Balances accuracy against the number of connections found. |
| `connectionTypes` | array[string] | No | `["colleague", "coauthor", "collaboration"]` | The types of connections to look for. **Why:** Allows focusing the analysis on specific relationship types. |

**Example `parameters` object:**
```json
{
  "maxPersonnel": 2000,
  "confidenceThreshold": 0.9,
  "connectionTypes": ["coauthor"]
}
```
*This example would analyze up to 2000 people, looking only for co-author relationships, and would only record a connection if the AI is 90% confident or more.*

#### 5.6.2. Response `result` Schema

```json
{
  "message": "Connection Detection completed successfully",
  "personnel_processed": 2000,
  "connections_detected": 4512,
  "connections_stored": 4512,
  "batches_processed": 20
}
```
*   `personnel_processed` (integer): The number of leads analyzed.
*   `connections_detected` (integer): The total number of potential connections identified by the AI.
*   `connections_stored` (integer): The number of connections that met the confidence threshold and were saved.
*   `batches_processed` (integer): The number of batches completed.

---

## 7. API Workflow & Integration Patterns

### 6.1. Step-by-Step Integration Workflow

Here is a complete, real-world example of how to integrate with the API from a JavaScript frontend.

**Scenario:** A user wants to run the `pubmed` scraper with custom parameters and see the progress.

**Tools:** We'll use a modern JavaScript framework (like React) with `async/await` and `fetch`.

```javascript
// --- 1. Define API functions ---

const API_BASE_URL = 'http://localhost:5001/api/v1';
const JWT_TOKEN = 'your_jwt_token'; // This should be managed securely

async function startTask(taskType, parameters) {
  const response = await fetch(`${API_BASE_URL}/tasks/start`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${JWT_TOKEN}`,
    },
    body: JSON.stringify({
      task_type: taskType,
      parameters: parameters,
    }),
  });

  if (!response.ok) {
    const errorData = await response.json();
    throw new Error(errorData.error || 'Failed to start task');
  }

  return response.json(); // Returns { task_id, status }
}

async function getTaskStatus(taskId) {
  const response = await fetch(`${API_BASE_URL}/tasks/${taskId}/status`, {
    headers: {
      'Authorization': `Bearer ${JWT_TOKEN}`,
    },
  });

  if (!response.ok) {
    const errorData = await response.json();
    throw new Error(errorData.error || 'Failed to get task status');
  }

  return response.json(); // Returns the full TaskStatus object
}


// --- 2. Implement the workflow in a UI component (e.g., React) ---

function PubMedScraperComponent() {
  const [taskId, setTaskId] = useState(null);
  const [taskStatus, setTaskStatus] = useState(null);
  const [error, setError] = useState(null);

  // Polling effect
  useEffect(() => {
    if (!taskId) return;

    const intervalId = setInterval(async () => {
      try {
        const status = await getTaskStatus(taskId);
        setTaskStatus(status);

        if (status.status === 'completed' || status.status === 'failed' || status.status === 'cancelled') {
          clearInterval(intervalId);
          setTaskId(null); // Stop polling
        }
      } catch (err) {
        setError(err.message);
        clearInterval(intervalId);
      }
    }, 3000); // Poll every 3 seconds

    return () => clearInterval(intervalId); // Cleanup on unmount
  }, [taskId]);

  const handleRunScraper = async () => {
    setError(null);
    setTaskStatus(null);
    try {
      const params = {
        query: '("organ-on-a-chip") AND ("liver")',
        maxResult": 500,
      };
      const { task_id } = await startTask('pubmed', params);
      setTaskId(task_id);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div>
      <button onClick={handleRunScraper} disabled={!!taskId}>
        Run PubMed Scraper
      </button>

      {error && <div className="error">Error: {error}</div>}

      {taskStatus && (
        <div className="status-card">
          <h3>Task Status</h3>
          <p>ID: {taskStatus.task_id}</p>
          <p>Type: {taskStatus.task_type}</p>
          <p>Status: <strong>{taskStatus.status}</strong></p>
          
          {taskStatus.status === 'running' && (
            <>
              <p>Progress: {taskStatus.progress}%</p>
              <div className="progress-bar">
                <div style={{ width: `${taskStatus.progress}%` }}></div>
              </div>
              <p>Step: {taskStatus.current_step}</p>
            </>
          )}

          {taskStatus.status === 'completed' && (
            <div className="result">
              <h4>Result:</h4>
              <pre>{JSON.stringify(taskStatus.result, null, 2)}</pre>
            </div>
          )}

          {taskStatus.status === 'failed' && (
            <div className="error">
              <h4>Task Failed:</h4>
              <p>{taskStatus.error}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
```

### 8.2. Polling Patterns & Recommendations

Polling is essential, but inefficient polling can overload the server and client.

*   **Optimal Timing:** Start with a 2-3 second interval. There's no need to poll faster, as the backend updates are not instantaneous.
*   **Exponential Backoff (Advanced):** For very long tasks, consider an exponential backoff strategy. Poll every 2 seconds for the first 30 seconds, then every 5 seconds for the next 2 minutes, then every 15 seconds thereafter. This reduces load for long-running background jobs.
*   **Stop Polling:** Always clear the polling interval once the task reaches a terminal state (`completed`, `failed`, `cancelled`).
*   **Use `last_updated`:** Before making a request, you can check the `taskStatus.last_updated` timestamp. If it hasn't changed since your last poll, you could consider skipping the next poll cycle.

### 8.3. Advanced Integration: Task Chaining

The API does not have a built-in server-side task chaining mechanism. Chaining must be implemented on the frontend.

**Scenario:** After a `pubmed` scrape completes, automatically start an `organization_linking` task to process the new data.

```javascript
// In the polling useEffect from the previous example...

useEffect(() => {
  if (!taskId) return;

  const poll = async () => {
    const status = await getTaskStatus(taskId);
    setTaskStatus(status);

    if (status.status === 'completed') {
      clearInterval(intervalId);
      setTaskId(null);

      // --- TASK CHAINING LOGIC ---
      if (status.task_type === 'pubmed') {
        console.log('PubMed task complete. Starting organization linking...');
        // Start the next task with default parameters
        const nextTask = await startTask('organization_linking', {});
        setTaskId(nextTask.task_id); // The effect will now poll the new task
      }
      // --- END CHAINING LOGIC ---

    } else if (status.status === 'failed' || status.status === 'cancelled') {
      clearInterval(intervalId);
      setTaskId(null);
    }
  };

  const intervalId = setInterval(poll, 3000);
  return () => clearInterval(intervalId);
}, [taskId]);
```

---

## 9. Complete Error Handling Reference

A robust frontend must anticipate and handle errors gracefully.

| Status Code | Error Code (from response) | Scenario | Frontend Recovery Strategy |
| :--- | :--- | :--- | :--- |
| 400 Bad Request | `INVALID_REQUEST` | The request body was not valid JSON. | This is a developer error. Ensure `JSON.stringify` is used correctly. Log the error for debugging. |
| 400 Bad Request | `MISSING_PARAMETERS` | `task_type` or `script_id` was not provided. | This is a developer error. Ensure the `startTask` function is called with the correct arguments. |
| 400 Bad Request | (Varies) | A parameter failed validation (e.g., `Invalid maxResult...`). | Display the specific error message to the user so they can correct their input. This is a user input error. |
| 401 Unauthorized | N/A | The JWT is missing, expired, or invalid. | Redirect the user to the login page or trigger a token refresh flow. |
| 404 Not Found | `NOT_FOUND` | The requested `task_id` does not exist. | This can happen if the server restarted (clearing in-memory tasks) or the ID is incorrect. Inform the user the task was not found and reset the UI state. |
| 500 Internal Server Error | `PIPELINE_START_ERROR`, `STATUS_ERROR`, etc. | An unexpected error occurred on the server. | This is a server-side issue. Display a generic "An unexpected error occurred, please try again later" message. Log the full error details for the backend team to investigate. Implement a retry mechanism with exponential backoff. |

**Retry Logic:** For 500-series errors, a simple retry pattern is effective.

```javascript
async function fetchWithRetry(url, options, retries = 3, delay = 1000) {
  try {
    return await fetch(url, options);
  } catch (err) {
    if (retries > 0) {
      await new Promise(resolve => setTimeout(resolve, delay));
      // Exponential backoff: double the delay for the next retry
      return fetchWithRetry(url, options, retries - 1, delay * 2);
    } else {
      throw err;
    }
  }
}
```

---

## 10. Production Deployment & Security

### 10.1. Environment Configuration

The API's behavior is configured via environment variables on the server. While the frontend doesn't set these, it's important to know they exist:

*   `FLASK_ENV`: Should be `production` in a live environment.
*   `JWT_SECRET_KEY`: The secret used to sign tokens.
*   `CORS_ORIGINS`: A comma-separated list of allowed frontend URLs. Your production frontend URL **must** be in this list.

### 10.2. Security Considerations

*   **Token Storage:** On the frontend, store the JWT securely. `HttpOnly` cookies are the most secure method. If using local storage, be aware of XSS vulnerabilities.
*   **Input Sanitization:** While the backend validates parameters, always sanitize user input on the frontend as a first line of defense, especially for string parameters like `query`.
*   **Rate Limiting:** The backend does not currently implement user-specific rate limiting. Avoid building UI patterns that could send thousands of requests in a short period (e.g., starting a task on every keystroke). Use debouncing for user inputs that trigger API calls.

### 10.3. Monitoring and Logging

*   **Correlation ID:** Every task is assigned a unique `task_id` which also acts as a `correlation_id` in the backend logs. If a user reports a problem with a specific task, providing the `task_id` to the backend team will allow them to instantly find all relevant logs for that operation.
*   **Frontend Logging:** Implement a logging service (e.g., Sentry, LogRocket) on the frontend. When you catch an error from the API, log the error response, the original request parameters, and the `task_id` (if available). This provides a complete picture for debugging.
