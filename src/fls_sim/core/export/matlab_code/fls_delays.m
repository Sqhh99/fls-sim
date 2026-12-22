function tau = fls_delays(s, r, u)
%FLS_DELAYS  Two-way travel times (points x elements) to range r and sine of bearing u.
px = r(:) .* sqrt(max(1 - u(:).^2, 0));
py = r(:) .* u(:);
out = sqrt((px - s.tx(1)).^2 + (py - s.tx(2)).^2 + s.tx(3)^2);
back = sqrt((px - s.pos(:, 1).').^2 + (py - s.pos(:, 2).').^2 + (s.pos(:, 3).').^2);
tau = (out + back) / s.c;
end
