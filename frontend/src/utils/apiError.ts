import axios from "axios";

interface ValidationError {
  loc?: Array<string | number>;
  msg?: string;
}

interface ErrorResponse {
  detail?: string | ValidationError[];
}

export function getApiErrorMessage(
  error: unknown,
): string {
  if (axios.isAxiosError<ErrorResponse>(error)) {
    if (!error.response) {
      return (
        "Unable to connect to the PTBiz server. " +
        "Please check your connection and try again."
      );
    }

    const detail = error.response.data?.detail;

    if (typeof detail === "string") {
      return detail;
    }

    if (Array.isArray(detail)) {
      return detail
        .map((item) => {
          const field = item.loc
            ?.filter((part) => part !== "body")
            .join(".");

          const message =
            item.msg ?? "Invalid value";

          return field
            ? `${field}: ${message}`
            : message;
        })
        .join("; ");
    }

    return `Request failed (${error.response.status}).`;
  }

  if (error instanceof Error) {
    return error.message;
  }

  return "An unexpected error occurred.";
}