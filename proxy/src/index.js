const CORS_HEADERS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
};


export default {
  async fetch(request, env) {
    let url = new URL(request.url);
    
    if (request.method === "OPTIONS") {
      return new Response(
        null,
        {
          status: 204,
          headers: CORS_HEADERS
        }
      );
    }

    // Only accept POST
    if (request.method !== "POST") {
      return Response.json(
        { ok: false, message: "Method not allowed" },
        { status: 405, headers: CORS_HEADERS }
      );
    }

    try {
      // Get webform data
      const formData = await request.json();

      console.log("Received lead:", formData);

      // Forward request to n8n
      const n8nResponse = await fetch(env.N8N_WEBHOOK_URL, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Webhook-Secret": env.N8N_SECRET,
        },
        body: JSON.stringify(formData),
      });

      // Check n8n response
      if (!n8nResponse.ok) {
        console.error("n8n error:", n8nResponse.status);

        return Response.json(
          { ok: false, message: "Failed to forward lead" },
          { status: 502, headers: CORS_HEADERS }
        );
      }

      const result = await n8nResponse.text();

      console.log("n8n response:", result);

      return Response.json(
        { ok: true, message: "Lead received" },
        { status: 200, headers: CORS_HEADERS }
      );

    } catch (error) {
      console.error("Worker error:", error);

      return Response.json(
        { ok: false, message: "Internal server error" },
        { status: 500, headers: CORS_HEADERS }
      );
    }
  },
};
