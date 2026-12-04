import random
import smtplib
from email.mime.text import MIMEText
import streamlit as st

from database import (
    LOCKOUT_MINUTES,
    MAX_FAILED_ATTEMPTS,
    check_lockout,
    get_email_for_username,
    get_user_role,
    init_db,
    login_user,
    record_failed_attempt,
    register_user,
    reset_login_attempts,
    update_password,
)


def send_otp_email(to_email, otp):
    try:
        sender_email = st.secrets["SMTP_EMAIL"]
        sender_password = str(st.secrets["SMTP_PASSWORD"]).replace(" ", "")
    except Exception as e:
        return False, f"Secrets configuration error: {e}"

    if not sender_email or not sender_password:
        return False, "SMTP Email or Password missing in Streamlit Secrets."

    msg = MIMEText(f"Your OTP for resetting Visionary Analytics password is: {otp}")
    msg["Subject"] = "Password Reset OTP - Visionary Analytics"
    msg["From"] = sender_email
    msg["To"] = to_email

    try:
        server = smtplib.SMTP("smtp.gmail.com", 587)
        server.starttls()
        server.login(sender_email, sender_password)
        server.sendmail(sender_email, to_email, msg.as_string())
        server.quit()
        return True, "OTP Sent Successfully"
    except Exception as e:
        return False, str(e)


def render_auth_page():
    init_db()
    col1, col2, col3 = st.columns([1, 2, 1])

    with col2:
        st.markdown("<h2 style='text-align: center;'>🔐 User Authentication</h2>", unsafe_allow_html=True)
        st.caption("Login to access Visionary Analytics")

        tab1, tab2, tab3 = st.tabs(["Login", "Register", "Forgot Password"])

        # ------------ TAB 1: LOGIN ------------
        with tab1:
            username = st.text_input("👤 Username", key="login_user")
            password = st.text_input("🔒 Password", type="password", key="login_pass")
            login_role = st.selectbox("🔑 Login As", ["User", "Admin"], key="login_role_select")

            if st.button("Login", use_container_width=True, type="primary"):
                clean_user = username.strip()
                if clean_user and password:
                    remaining_sec = check_lockout(clean_user)
                    if remaining_sec > 0:
                        mins = remaining_sec // 60
                        secs = remaining_sec % 60
                        st.error(f"🔒 Account temporarily locked. Try again in {mins}m {secs}s.")
                    else:
                        user = login_user(clean_user, password)
                        if user:
                            db_role = (get_user_role(clean_user) or "user").strip().lower()
                            selected = login_role.strip().lower()

                            if db_role == selected:
                                reset_login_attempts(clean_user)
                                st.session_state.logged_in = True
                                st.session_state.username = user[1]
                                st.session_state.role = db_role
                                st.toast(f"Welcome back, {user[1]}!", icon="👋")
                                st.rerun()
                            else:
                                st.error(f"❌ Account '{clean_user}' is not registered as {login_role}.")
                        else:
                            attempts_left = record_failed_attempt(clean_user)
                            if attempts_left is not None:
                                if attempts_left <= 0:
                                    st.error(
                                        f"⛔ Too many failed attempts! Account locked for {LOCKOUT_MINUTES} minute(s)."
                                    )
                                else:
                                    st.error(
                                        f"❌ Invalid Username or Password. {attempts_left} attempt(s) left before lockout."
                                    )
                            else:
                                st.error("❌ Invalid Username or Password.")
                else:
                    st.warning("⚠️ Please fill in all fields.")

        # ------------ TAB 2: REGISTER ------------
        with tab2:
            reg_username = st.text_input("👤 Username", key="reg_user")
            reg_email = st.text_input("📧 Email", key="reg_email")
            reg_password = st.text_input("🔒 Password", type="password", key="reg_pass")

            if st.button("Register", use_container_width=True, type="primary"):
                if reg_username.strip() and reg_email.strip() and reg_password:
                    status = register_user(reg_username.strip(), reg_password, reg_email.strip(), role="user")
                    if status == "SUCCESS":
                        st.success("🎉 Account created successfully! Please switch to Login tab.")
                    elif status in ("USERNAME_EXISTS", "EMAIL_EXISTS"):
                        st.error("⚠️ Username or Email already exists.")
                    else:
                        st.error("❌ Could not register user due to a database error.")
                else:
                    st.warning("⚠️ Please fill all fields.")

        # ------------ TAB 3: FORGOT PASSWORD ------------
        with tab3:
            st.subheader("Reset Password")
            user_identifier = st.text_input("👤 Username", key="reset_identifier")

            if st.button("Send OTP", key="send_otp_btn", use_container_width=True):
                clean_id = user_identifier.strip()
                if clean_id:
                    recipient_email = get_email_for_username(clean_id)
                    if recipient_email:
                        generated_otp = str(random.randint(100000, 999999))
                        st.session_state["otp_generated"] = generated_otp
                        st.session_state["reset_user_id"] = clean_id

                        with st.spinner("Sending OTP..."):
                            success, msg = send_otp_email(recipient_email, generated_otp)

                        if success:
                            st.session_state["otp_sent"] = True
                            st.success(f"📩 OTP sent successfully to registered email ({recipient_email})!")
                        else:
                            st.session_state["otp_sent"] = False
                            st.error(f"❌ Failed to send email: {msg}")
                    else:
                        st.error("❌ Username not found in database.")
                else:
                    st.warning("⚠️ Please enter Username.")

            if st.session_state.get("otp_sent", False):
                st.divider()
                entered_otp = st.text_input("🔑 Enter OTP", key="reset_otp_input")
                new_pass = st.text_input("🔒 New Password", type="password", key="reset_new_pass")
                confirm_new_pass = st.text_input("🔒 Confirm New Password", type="password", key="reset_conf_pass")

                if st.button("Update Password", use_container_width=True, type="primary"):
                    if not entered_otp or not new_pass or not confirm_new_pass:
                        st.warning("⚠️ Please fill all fields.")
                    elif new_pass != confirm_new_pass:
                        st.error("❌ New passwords do not match.")
                    elif entered_otp != st.session_state.get("otp_generated", ""):
                        st.error("❌ Invalid OTP.")
                    else:
                        reset_target = st.session_state.get("reset_user_id")
                        update_password(reset_target, new_pass)
                        reset_login_attempts(reset_target)
                        st.success("✅ Password updated successfully! Switch to Login tab to log in.")
                        st.session_state["otp_sent"] = False
                        st.session_state["otp_generated"] = None
