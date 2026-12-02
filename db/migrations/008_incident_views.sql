-- G5-04: GET /incidents/{id} is polled every 3–30 seconds. Keep the first-view
-- existence check bounded by (actor, target), without scanning the hash chain.
-- The check and insert are serialized by the existing audit advisory lock.
CREATE INDEX audit_incident_view_actor_target_idx ON audit_log (actor, target)
    WHERE action = 'incident.view';
